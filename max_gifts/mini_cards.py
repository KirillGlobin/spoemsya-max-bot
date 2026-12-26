"""Free template postcards. The app renders the design and this module stores and delivers it."""
import os
import ssl
import subprocess
import time
from dataclasses import replace
from urllib.error import URLError
from urllib.parse import quote, unquote
from uuid import UUID, uuid4

import httpx
import psycopg
from .analytics import record_choice
from fastapi import Header, HTTPException, Request
from imageio_ffmpeg import get_ffmpeg_exe
from starlette.concurrency import run_in_threadpool

from .dialog import LimitReached, media, transition
from .chat_navigation import navigation_only
from .gifts import issue_gift, queue_bundle_result
from .jobs import current, services
from .mini_creation import AUDIO_TYPES, MAX_AUDIO, active_stage, save
from .worker import deliver

MAX_JPG = 1_500_000


async def body_bytes(request, limit):
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > limit:
            raise HTTPException(413, "Файл слишком большой.")
        data.extend(part)
    if not data:
        raise HTTPException(422, "Файл пуст.")
    return bytes(data)


def clean_jpeg(data, *, generated=False):
    """Decode and re-encode one bounded frame, without metadata or external reads."""
    source = "png_pipe" if generated and data.startswith(b"\x89PNG\r\n\x1a\n") else "mjpeg"
    command = [get_ffmpeg_exe(), "-nostdin", "-v", "error", "-protocol_whitelist", "pipe",
               "-max_pixels", "2000000", "-f", source, "-i", "pipe:0", "-frames:v", "1",
               "-vf", "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:white",
               "-map_metadata", "-1", "-threads", "1", "-q:v", "3", "-f", "mjpeg", "pipe:1"]
    try:
        result = subprocess.run(command, input=data, capture_output=True, check=True, timeout=8).stdout
    except (subprocess.SubprocessError, OSError):
        raise HTTPException(422, "Не удалось открыть открытку. Создайте её заново.") from None
    if not result.startswith(b"\xff\xd8") or len(result) > MAX_JPG:
        raise HTTPException(422, "Не удалось подготовить JPG.")
    return result


def upload_image(data, token):
    ca = os.getenv("SSL_CERT_FILE")
    verify = ssl.create_default_context(cafile=ca) if ca else True
    with httpx.Client(timeout=12, trust_env=False, verify=verify) as client:
        reply = client.post("https://platform-api2.max.ru/uploads", params={"type": "image"},
                            headers={"Authorization": token})
        reply.raise_for_status()
        url = httpx.URL(reply.json()["url"])
        if url.scheme != "https" or not url.host or not (
            url.host.endswith(".oneme.ru") or url.host.endswith(".max.ru")
        ) or url.port not in (443, None) or url.username or url.password:
            raise ValueError("Invalid MAX upload host")
        uploaded = client.post(url, files={"data": ("postcard.jpg", data, "image/jpeg")})
        uploaded.raise_for_status()
        result = uploaded.json()
        attachment = result.get("token")
        if not attachment and isinstance(result.get("photos"), dict):
            attachment = next((p.get("token") for p in result["photos"].values()
                               if isinstance(p, dict) and p.get("token")), None)
        if not isinstance(attachment, str) or not attachment:
            raise ValueError("Missing MAX image token")
        return attachment


def new_postcard(dsn, store, uid, request_id, label, data, token, *, generated=False, brief=None):
    delivery = f"mini-card:{uid}:{request_id}"
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"cards:{uid}",))
        row = conn.execute(
            "SELECT object_key FROM card_files WHERE user_id=%s AND request_id=%s",
            (uid, request_id),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users(user_id,first_seen_at,last_seen_at) VALUES(%s,now(),now()) ON CONFLICT DO NOTHING",
                (uid,),
            )
            conn.execute(
                "INSERT INTO card_files(user_id,request_id,object_key) VALUES(%s,%s,%s)",
                (uid, request_id, f"cards/{uuid4().hex}.jpg"),
            )
    # Lock only this card. If an external step fails, the same request may safely resume.
    with psycopg.connect(dsn) as conn:
        key, gift_id = conn.execute(
            "SELECT object_key,gift_id FROM card_files WHERE user_id=%s AND request_id=%s FOR UPDATE",
            (uid, request_id),
        ).fetchone()
        if gift_id:
            return gift_id
        img = clean_jpeg(data, generated=generated)
        store.s3.put_object(Bucket=store.bucket, Key=key, Body=img, ContentType="image/jpeg")
        attachment = upload_image(img, token)
        bundle = conn.execute(
            "SELECT id FROM mini_bundles WHERE user_id=%s AND card_request=%s", (uid, request_id),
        ).fetchone() if navigation_only() else None
        if not issue_gift(conn, uid, delivery, label, {"image": attachment}, notify=not bundle):
            raise RuntimeError("Duplicate card delivery")
        gift_id, expiry = conn.execute(
            "SELECT id,expires_at FROM gifts WHERE delivery_key=%s AND user_id=%s", (delivery, uid)
        ).fetchone()
        conn.execute(
            "UPDATE card_files SET gift_id=%s,expires_at=%s,brief=%s WHERE user_id=%s AND request_id=%s",
            (gift_id, expiry, brief, uid, request_id),
        )
        if bundle:
            queue_bundle_result(conn, uid, bundle[0])
        return gift_id


def draft_state(conn, uid):
    row = conn.execute("SELECT stage,revision,data FROM drafts WHERE user_id=%s", (uid,)).fetchone()
    if not row:
        return {"revision": 0, "inscription": "", "waiting": False, "voice": "speech" in services(conn, uid)}
    stage, revision, data = row
    state = {"revision": revision, "inscription": data.get("card", ""),
             "waiting": stage == "waiting" and data.get("speech_target") == "card",
             "voice": "speech" in services(conn, uid)}
    if stage == "card" and not state["waiting"]:
        job = conn.execute("SELECT status FROM ai_jobs WHERE user_id=%s AND revision=%s AND kind='speech'",
                           (uid, revision - 1)).fetchone()
        if job and job[0] != "ok":
            state["error"] = "Не удалось разобрать голосовое. Попробуйте ещё раз или напишите текст."
    return state


def schedule_voice(dsn, uid, revision, audio):
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "INSERT INTO users(user_id,first_seen_at,last_seen_at) VALUES(%s,now(),now()) ON CONFLICT DO NOTHING",
            (uid,),
        )
        conn.execute(
            "INSERT INTO drafts(user_id,stage,revision) VALUES(%s,'menu',0) ON CONFLICT DO NOTHING", (uid,)
        )
        d = current(conn, uid)
        if d.revision != revision or active_stage(d) == "waiting":
            raise HTTPException(409, "Сначала дождитесь текущей задачи или переоткройте открытку.")
        actions = services(conn, uid)
        if "speech" not in actions:
            raise HTTPException(503, "Голосовой ввод недоступен. Напишите текст.")
        if d.stage not in {"card", "card_review"}:
            d, _ = transition(d, action="start", services=actions)
        try:
            updated, _ = transition(replace(d, stage="card"), audio=audio, services=actions)
        except LimitReached as exc:
            raise HTTPException(429, str(exc) or "Лимит голосового ввода на сегодня исчерпан.") from None
        save(conn, uid, updated)
        return draft_state(conn, uid)


def register_cards(app, dsn, owner, token, store):
    @app.get("/app/api/cards/draft")
    def postcard_draft(x_max_init_data: str = Header(default="")):
        with psycopg.connect(dsn) as conn:
            return draft_state(conn, owner(x_max_init_data))

    @app.post("/app/api/cards/voice")
    async def postcard_voice(request: Request, revision: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if mime not in AUDIO_TYPES:
            raise HTTPException(415, "Этот формат голосового не поддерживается.")
        recording = await body_bytes(request, MAX_AUDIO)
        return await run_in_threadpool(schedule_voice, dsn, uid, revision, recording)

    @app.post("/app/api/cards")
    async def create_card(request: Request, x_card_request: UUID = Header(), x_card_title: str = Header(),
                          x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if request.headers.get("content-type") != "image/jpeg":
            raise HTTPException(415, "Ожидается открытка в JPG.")
        title = " ".join(unquote(x_card_title).split())[:65] or "Открытка"
        data = await body_bytes(request, MAX_JPG)
        try:
            gift_id = await run_in_threadpool(new_postcard, dsn, store, uid, x_card_request, title, data, token)
        except (httpx.HTTPError, ValueError, LookupError, RuntimeError):
            raise HTTPException(502, "Не получилось доставить открытку в MAX. Попробуйте ещё раз.") from None
        return {"gift": gift_id}

    def card(uid, gift_id):
        with psycopg.connect(dsn) as conn:
            row = conn.execute(
                """SELECT g.label,g.assets->>'image',f.object_key,g.expires_at
                   FROM gifts g LEFT JOIN card_files f ON f.gift_id=g.id AND f.user_id=g.user_id
                   WHERE g.id=%s AND g.user_id=%s AND g.expires_at>now()
                     AND g.assets ? 'image' AND NOT g.assets ? 'audio1'""",
                (gift_id, uid),
            ).fetchone()
        if not row:
            raise HTTPException(404, "Открытка недоступна.")
        return row

    @app.get("/app/api/cards/{gift_id}/file")
    def card_file(gift_id: int, x_max_init_data: str = Header(default="")):
        label, _, key, expires = card(owner(x_max_init_data), gift_id)
        if not key:
            raise HTTPException(404, "Эта открытка доступна в чате.")
        ttl = min(300, int(expires.timestamp() - time.time()))
        if ttl <= 0:
            raise HTTPException(404, "Срок хранения истёк.")
        filename = label + ".jpg"
        params = dict(Bucket=store.bucket, Key=key)
        preview = store.s3.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)
        params["ResponseContentDisposition"] = "attachment; filename*=UTF-8''" + quote(filename)
        download = store.s3.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)
        return {"preview": preview, "download": download, "filename": filename}

    @app.post("/app/api/cards/{gift_id}/share")
    def share_card(gift_id: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        label, attachment, _, _ = card(uid, gift_id)
        try:
            mid = deliver(uid, {"attachments": [media("image", attachment)]}, token)
        except (URLError, TimeoutError):
            raise HTTPException(502, "MAX не принял открытку. Попробуйте позже.") from None
        if not mid:
            raise HTTPException(502, "Откройте открытку в чате со «Споёмся».")
        with psycopg.connect(dsn) as conn:
            record_choice(conn, uid, "share")
        return {"mid": mid, "chatType": "DIALOG"}
