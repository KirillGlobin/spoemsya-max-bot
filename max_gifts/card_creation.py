"""Queue and deliver Nano Banana postcards with at most one paid submit per request."""
import base64
import binascii
import json
import logging
import os
import time
from io import BytesIO
from threading import BoundedSemaphore
from uuid import UUID

import httpx
import psycopg
from .analytics import record_choice
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Header, HTTPException, Request
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from starlette.concurrency import run_in_threadpool

MODEL = "nano-banana-2-1"
KIE_API = "https://api.kie.ai/api/v1/jobs/"
KIE_UPLOAD = "https://kieai.redpandaai.co/api/file-base64-upload"
ACTIVE = ("queued", "sending", "polling", "unknown")
PACK_SIZE = 4
LOGGER = logging.getLogger(__name__)
MAX_REFERENCE = 18_000_000
PHOTO_FORMATS = ("JPEG", "PNG", "WEBP", "HEIF", "AVIF", "GIF", "BMP", "TIFF", "MPO")
PHOTO_DECODERS = BoundedSemaphore(2)
register_heif_opener()


def enabled(uid):
    return os.getenv("CARD_AI_ENABLED") == "1" and os.getenv("GENERATION_USER_ID") in ("*", str(uid))


def public(row):
    return None if row is None else dict(request=str(row[0]), status=row[1], gift=row[2],
                                          source_gift=row[3], pack_id=str(row[4]) if row[4] else None)


def welcome_offer(conn, uid):
    """Keep the original claim while either half is being prepared or can be retried."""
    if not enabled(uid) or os.getenv("MUSIC_ENABLED") != "1":
        return None
    row = conn.execute(
        """SELECT u.welcome_completed_at,b.id FROM users u
           LEFT JOIN mini_bundles b ON b.user_id=u.user_id AND b.id=u.welcome_bundle_id
             AND b.created_at>now()-interval '30 days'
           WHERE u.user_id=%s""", (uid,),
    ).fetchone()
    if row and row[0]:
        return None
    if row and row[1]:
        return {"pending": str(row[1])}
    return {"available": True}


def pack_state(conn, uid):
    row = conn.execute(
        "SELECT id,remaining FROM card_packs WHERE user_id=%s AND remaining>0", (uid,),
    ).fetchone()
    return dict(id=str(row[0]), remaining=row[1]) if row else None


def latest(conn, uid):
    return public(conn.execute(
        """SELECT request_id,status,gift_id,source_gift_id,pack_id FROM card_creation_jobs
           WHERE user_id=%s AND created_at>now()-interval '30 days'
           ORDER BY created_at DESC LIMIT 1""", (uid,),
    ).fetchone())


def normalize_reference(photo):
    try:
        with PHOTO_DECODERS, Image.open(BytesIO(photo), formats=PHOTO_FORMATS) as source:
            if source.width * source.height > 55_000_000:
                raise HTTPException(422, "Фото слишком большое по размеру кадра. Попробуйте уменьшить его.")
            source.thumbnail((1600, 1600))
            image = ImageOps.exif_transpose(source)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            result = BytesIO()
            image.convert("RGB").save(result, "JPEG", quality=88)
            return result.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Файл не открылся как фото. Попробуйте другое изображение.") from None


def source_object(conn, uid, gift):
    row = conn.execute(
        """SELECT object_key FROM card_files WHERE user_id=%s AND gift_id=%s AND expires_at>now()""",
        (uid, gift),
    ).fetchone()
    return row[0] if row else None


def read_reference(encoded):
    photo = None if encoded is None else base64.b64decode(encoded, validate=True)
    if photo is not None and len(photo) > MAX_REFERENCE:
        raise HTTPException(413, "Файл больше 18 МБ. Выберите фото поменьше.")
    return photo


def enqueue(dsn, uid, request_id, description, photo, source_gift, pack=None, art_style=""):
    photo = normalize_reference(photo) if photo is not None else None
    with psycopg.connect(dsn) as conn:
        job = enqueue_in(conn, uid, request_id, description, photo, source_gift, pack=pack, art_style=art_style,
                         standalone=True)
        return {**job, "pack": pack_state(conn, uid)}


def enqueue_in(conn, uid, request_id, description, photo, source_gift=None, *, pack=None, art_style="", standalone=False):
    if not isinstance(art_style, str) or len(art_style) > 280:
        raise HTTPException(422, "Опишите стиль открытки в пределах 280 символов.")
    # Reserve one active card and update the user's pack atomically.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"card-creation:{uid}",))
    existing = conn.execute(
        "SELECT request_id,status,gift_id,source_gift_id,pack_id FROM card_creation_jobs WHERE user_id=%s AND request_id=%s",
        (uid, request_id),
    ).fetchone()
    if existing:
        return public(existing)
    if source_gift and not source_object(conn, uid, source_gift):
        raise HTTPException(404, "Исходная открытка недоступна или срок её хранения истёк.")
    if conn.execute(
        "SELECT 1 FROM card_creation_jobs WHERE user_id=%s AND status=ANY(%s)", (uid, list(ACTIVE)),
    ).fetchone():
        raise HTTPException(409, "Дождитесь, пока будет готова предыдущая открытка.")
    conn.execute(
        "INSERT INTO users(user_id,first_seen_at,last_seen_at) VALUES(%s,now(),now()) ON CONFLICT DO NOTHING", (uid,),
    )
    pack_id = None
    if pack is not None:
        if source_gift is not None:
            raise HTTPException(422, "Переделка не использует открытку из пакета.")
        current = pack_state(conn, uid)
        if pack == "new" and current is None:
            pack_id = conn.execute(
                "INSERT INTO card_packs(user_id,remaining) VALUES(%s,%s) RETURNING id", (uid, PACK_SIZE),
            ).fetchone()[0]
        elif current and current["id"] == pack:
            pack_id = pack
        else:
            raise HTTPException(409, "Пакет изменился. Проверьте остаток и подтвердите ещё раз.")
    if standalone and source_gift is None and pack in (None, "new"):
        record_choice(conn, uid, "pack" if pack else "card")
    return public(conn.execute(
        """INSERT INTO card_creation_jobs(user_id,request_id,description,photo,source_gift_id,pack_id,art_style)
           VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING request_id,status,gift_id,source_gift_id,pack_id""",
        (uid, request_id, description, photo, source_gift, pack_id, art_style.strip() or None),
    ).fetchone())


def register_card_creation(app, dsn, owner):
    from .mini_cards import body_bytes

    @app.get("/app/api/cards/creation")
    def card_creation(x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if not enabled(uid):
            return {"enabled": False, "job": None, "pack": None}
        with psycopg.connect(dsn) as conn:
            return {"enabled": True, "job": latest(conn, uid), "pack": pack_state(conn, uid),
                    "welcome": welcome_offer(conn, uid)}

    @app.post("/app/api/cards/creation", status_code=202)
    async def create_illustration(request: Request, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if not enabled(uid):
            raise HTTPException(503, "Создание картинки пока недоступно.")
        data = await body_bytes(request, MAX_REFERENCE * 4 // 3 + 16_000)
        try:
            payload = json.loads(data)
            request_id = UUID(payload["request"])
            description = payload["description"].strip()
            source_gift = payload.get("source_gift")
            if source_gift is not None and (type(source_gift) is not int or not 0 < source_gift < 2**63):
                raise ValueError("Invalid source gift")
            photo = read_reference(payload.get("photo"))
            pack = payload.get("pack")
            if pack is not None and pack != "new":
                pack = str(UUID(pack))
        except (ValueError, KeyError, TypeError, AttributeError, binascii.Error):
            raise HTTPException(422, "Проверьте описание и фото.") from None
        if not 4 <= len(description) <= 1500:
            raise HTTPException(422, "Опишите открытку в 4–1500 символах.")
        return await run_in_threadpool(enqueue, dsn, uid, request_id, description, photo, source_gift, pack,
                                       payload.get("art_style", ""))


def provider(client, url, key, *, body=None, params=None):
    if body is None:
        response = client.get(url, params=params, headers={"Authorization": f"Bearer {key}"})
    else:
        response = client.post(url, json=body, headers={"Authorization": f"Bearer {key}"})
    response.raise_for_status()
    reply = response.json()
    if reply.get("code") != 200:
        return None
    return reply.get("data") or {}


def media_url(raw):
    url = httpx.URL(raw)
    if (url.scheme != "https" or url.username or url.password or url.port not in (443, None)
            or url.host not in ("tempfile.redpandaai.co", "tempfile.aiquickdraw.com", "file.aiquickdraw.com",
                                "file.kie.ai", "tempfile.kie.ai")):
        raise ValueError("Unexpected image URL")
    return url


def download(client, raw):
    data = bytearray()
    with client.stream("GET", media_url(raw)) as response:
        response.raise_for_status()
        for block in response.iter_bytes():
            data.extend(block)
            if len(data) > 12_000_000:
                raise ValueError("Image too large")
    return bytes(data)


def update(dsn, uid, request_id, status, *, task=None, gift=None):
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """UPDATE card_creation_jobs SET status=%s, provider_task=coalesce(%s,provider_task), gift_id=%s,
                 next_at=now()+CASE WHEN %s='unknown' THEN interval '2 minutes' ELSE interval '6 seconds' END, photo=NULL,
                 description=CASE WHEN %s='polling' THEN description ELSE NULL END
               WHERE user_id=%s AND request_id=%s AND status<>'ready' RETURNING pack_id""",
            (status, task, gift, status, status, uid, request_id),
        ).fetchone()
        if row and row[0] and status == "ready":
            conn.execute("UPDATE card_packs SET remaining=remaining-1 WHERE id=%s AND user_id=%s",
                         (row[0], uid))


def claim(dsn):
    with psycopg.connect(dsn) as conn:
        # Resume known tasks. An unconfirmed submission must never trigger an automatic second POST.
        conn.execute(
            """UPDATE card_creation_jobs SET status='polling',next_at=now()
               WHERE status='unknown' AND provider_task IS NOT NULL"""
        )
        conn.execute(
            """UPDATE card_creation_jobs SET status='failed'
               WHERE status='unknown' AND provider_task IS NULL AND next_at<=now()"""
        )
        conn.execute(
            """UPDATE card_creation_jobs SET status='failed', description=NULL, photo=NULL
               WHERE status IN ('queued','polling') AND created_at<now()-interval '25 minutes'""",
        )
        conn.execute(
            """UPDATE card_creation_jobs SET status='unknown', next_at=now()+interval '2 minutes', description=NULL, photo=NULL
               WHERE status='sending' AND next_at<=now()""",
        )
        conn.execute("UPDATE song_requests SET brief=NULL,style=NULL WHERE brief IS NOT NULL AND created_at<now()-interval '30 days'")
        conn.execute("DELETE FROM card_creation_jobs WHERE created_at<now()-interval '30 days'")
        job = conn.execute(
            """SELECT user_id,request_id,status,description,photo,provider_task,source_gift_id,art_style FROM card_creation_jobs
               WHERE status IN ('queued','polling') AND next_at<=now()
               ORDER BY next_at LIMIT 1 FOR UPDATE SKIP LOCKED""",
        ).fetchone()
        if job:
            uid, request_id, status, *_ = job
            conn.execute(
                """UPDATE card_creation_jobs SET status=%s, next_at=now()+interval '2 minutes', photo=NULL
                   WHERE user_id=%s AND request_id=%s""",
                ("sending" if status == "queued" else status, uid, request_id),
            )
        return job


def process(dsn, client, key, token, store):
    from .mini_cards import new_postcard

    job = claim(dsn)
    if not job:
        return False
    uid, request_id, status, description, photo, task, source_gift, art_style = job
    if status == "queued":
        try:
            references = []
            if source_gift:
                with psycopg.connect(dsn) as conn:
                    object_key = source_object(conn, uid, source_gift)
                if not object_key:
                    raise ValueError("Original postcard unavailable")
                body = store.s3.get_object(Bucket=store.bucket, Key=object_key)["Body"]
                with body:
                    references.append(body.read())
            if photo:
                references.append(photo)
            images = []
            for reference in references:
                ref = provider(client, KIE_UPLOAD, key, body={
                    "base64Data": "data:image/jpeg;base64," + base64.b64encode(reference).decode(),
                    "uploadPath": "images/postcard-reference",
                })
                images.append(str(media_url(ref["downloadUrl"])))
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OSError, BotoCoreError, ClientError):
            update(dsn, uid, request_id, "failed")
            return True

        if source_gift:
            prompt = (
                "Edit the first reference image, an existing greeting card, following the user's corrections. "
                "Preserve the composition, people and exact wording wherever the user did not ask for changes. "
                "Use the second reference image if present as guidance for the changes. "
            )
        else:
            prompt = (
                "Create one polished square greeting card from the brief. If a reference is attached, use it "
                "according to the brief as a guide for the person, animal, place, object, scene or visual style. "
                "Preserve recognizable features when reproducing a subject. "
                "If the brief supplies exact wording, render it as written. Otherwise omit captions. "
            )
        if art_style:
            prompt += ("Apply this visual style to the artwork, preserving the subject and requested wording. "
                       "Do not print the style instructions on the card: " + art_style + ".\n")
        prompt += "No watermarks.\n\n" + description
        try:
            result = provider(client, KIE_API + "createTask", key, body={
                "model": MODEL, "input": {"prompt": prompt, "image_input": images,
                "resolution": "1K", "aspect_ratio": "1:1", "output_format": "png"},
            })
        except (httpx.HTTPError, ValueError):
            # A timeout may happen after a paid submit. Never repeat it automatically.
            update(dsn, uid, request_id, "unknown")
            return True
        task = (result or {}).get("taskId")
        update(dsn, uid, request_id, "polling" if task else ("failed" if result is None else "unknown"), task=task)
        return True

    try:
        result = provider(client, KIE_API + "recordInfo", key, params={"taskId": task}) or {}
        state = result.get("state")
        if state == "success":
            url = json.loads(result["resultJson"])["resultUrls"][0]
            prefix = "Новая версия · " if source_gift else "Открытка · "
            title = prefix + " ".join(description.split())[:48]
            brief = description
            if source_gift:
                with psycopg.connect(dsn) as conn:
                    row = conn.execute("SELECT brief FROM card_files WHERE user_id=%s AND gift_id=%s",
                                       (uid, source_gift)).fetchone()
                if row and row[0]:
                    brief = (row[0][:1100] + "\nИзменения: " + description)[:1500]
            gift = new_postcard(dsn, store, uid, request_id, title, download(client, url), token,
                                generated=True, brief=brief)
            update(dsn, uid, request_id, "ready", gift=gift)
        elif state == "fail":
            update(dsn, uid, request_id, "failed")
        else:
            update(dsn, uid, request_id, "polling")
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, LookupError, RuntimeError,
            HTTPException, BotoCoreError, ClientError) as error:
        LOGGER.warning("Card retrieval or delivery will retry: %s", type(error).__name__)
        # The claim lease spaces retries for temporary provider or storage failures.
    return True


def refresh_balance(dsn, client, key):
    with psycopg.connect(dsn) as conn:
        if not conn.execute("UPDATE dashboard_epoch SET requested=NULL,attempted=now() WHERE (requested IS NOT NULL OR attempted IS NULL OR attempted<now()-interval '1 minute') RETURNING singleton").fetchone():
            return
    try:
        result = client.get("https://api.kie.ai/api/v1/chat/credit",
                            headers={"Authorization": "Bearer " + key}, timeout=5).raise_for_status().json()
        if isinstance(result, dict) and result.get("code")==200 and isinstance(result.get("data"),(float,int)):
            with psycopg.connect(dsn) as conn:
                from .kie_billing import balance_update
                balance_update(conn, result["data"])
    except (httpx.HTTPError, ValueError):
        LOGGER.warning("Balance unavailable")


def run():
    from .storage import Songs

    dsn, key, token = (os.environ[name] for name in ("DATABASE_URL", "KIE_API_KEY", "MAX_BOT_TOKEN"))
    from .kie_billing import reconcile
    last_sync = -60
    store = Songs()
    with httpx.Client(timeout=25, trust_env=False) as client:
        while True:
            try:
                if time.monotonic()-last_sync >= 10:
                    last_sync = time.monotonic()
                    try:
                        refresh_balance(dsn, client, key)
                        reconcile(dsn, client, key)
                    except psycopg.Error as error:
                        LOGGER.warning("Billing unavailable: %s",type(error).__name__)
                if not process(dsn, client, key, token, store):
                    time.sleep(3)
            except psycopg.Error as error:
                LOGGER.warning("Card queue unavailable: %s", type(error).__name__)
                time.sleep(5)


if __name__ == "__main__":
    if os.getenv("CARD_AI_ENABLED") == "1":
        run()
    else:
        # Keep the optional DEV service idle if its feature flag is off.
        while True:
            time.sleep(60)
