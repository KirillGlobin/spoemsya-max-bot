"""One confirmed mini-app order queues both gifts in the same transaction."""
import json
import time
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

import psycopg
from .analytics import record_choice
from fastapi import Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .card_creation import enabled, enqueue_in, normalize_reference, read_reference, MAX_REFERENCE, welcome_offer
from .dialog import LimitReached
from .gifts import BUNDLE_FORWARD_HINT, bundle_media, queue_gift_messages
from .jobs import current
from .mini_cards import body_bytes
from .mini_creation import active_stage, CreateAction, mutate


def state(conn, uid, order_id):
    row = conn.execute(
        """SELECT b.song_gift_id, j.gift_id, j.status, d.stage, d.data, b.had_photo, p.id, p.remaining, u.welcome_bundle_id=b.id
           FROM mini_bundles b JOIN card_creation_jobs j
             ON j.user_id=b.user_id AND j.request_id=b.card_request
           JOIN users u ON u.user_id=b.user_id
           LEFT JOIN drafts d ON d.user_id=b.user_id
           LEFT JOIN card_packs p ON p.user_id=b.user_id AND p.remaining>0
           WHERE b.user_id=%s AND b.id=%s AND b.created_at>now()-interval '30 days'""",
        (uid, order_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Комплект недоступен.")
    song, card, status, stage, data, had_photo, pack_id, remaining, welcome = row
    if song:
        song_status = "ready"
    elif data and data.get("mini_bundle") == str(order_id) and (stage == "waiting" or data.get("resume") == "waiting"):
        song_status = "working"
    else:
        song_status = "failed"
    song_step = None
    if song_status == "working":
        song_step = "lyrics" if data.get("task") == "lyrics" else "files" if data.get("music_step") else "record"
    return dict(id=str(order_id), song=song, card=card, song_status=song_status, song_step=song_step,
                card_status=status, had_photo=had_photo, welcome=bool(welcome),
                pack={"id": str(pack_id), "remaining": remaining} if pack_id else None)


def start(dsn, uid, order_id, revision, description, photo, pack=None, art_style="", welcome=False):
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"bundle:{uid}",))
        existing = conn.execute(
            "SELECT 1 FROM mini_bundles WHERE user_id=%s AND id=%s", (uid, order_id),
        ).fetchone()
        if existing:
            return state(conn, uid, order_id)
        offer = welcome_offer(conn, uid)
        if welcome and not offer:
            raise HTTPException(409, "Подарочный комплект уже получен. Проверьте стоимость следующего заказа.")
        if offer and offer.get("pending"):
            return state(conn, uid, UUID(offer["pending"]))
        if offer:
            # Even a client with an old price must never spend a pack credit for the first bundle.
            pack = None
        draft = current(conn, uid)
        if draft.revision != revision or active_stage(draft) not in {"review", "approved"}:
            raise HTTPException(409, "Шаг заказа изменился. Вернитесь к черновику песни.")
        brief = (draft.history or description or "").strip()[:1500]
        if len(brief) < 3:
            raise HTTPException(422, "Добавьте в историю пару деталей для открытки.")
        enqueue_in(conn, uid, order_id, brief, photo, pack=pack, art_style=art_style)
        conn.execute(
            "INSERT INTO mini_bundles(user_id,id,card_request,brief,had_photo) VALUES(%s,%s,%s,%s,%s)",
            (uid, order_id, order_id, brief, photo is not None),
        )
        if offer:
            reserved = conn.execute(
                """UPDATE users SET welcome_bundle_id=%s,welcome_reserved_at=now()
                   WHERE user_id=%s AND welcome_completed_at IS NULL RETURNING user_id""",
                (order_id, uid),
            ).fetchone()
            if not reserved:
                raise HTTPException(409, "Подарочный комплект уже получен. Откройте заказ заново.")
        try:
            mutate(conn, uid, CreateAction(revision=revision, action="generate"), bundle=order_id)
            if not offer:
                record_choice(conn, uid, "song" if pack else "pair")
        except LimitReached as error:
            raise HTTPException(429, str(error) or "Лимит на сегодня исчерпан. История сохранена.") from None
        return state(conn, uid, order_id)


def retry_card(dsn, uid, order_id, photo):
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """SELECT b.brief,b.had_photo,j.status,j.pack_id,j.art_style FROM mini_bundles b JOIN card_creation_jobs j
               ON j.user_id=b.user_id AND j.request_id=b.card_request
               WHERE b.user_id=%s AND b.id=%s FOR UPDATE OF b""", (uid, order_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Комплект недоступен.")
        brief, had_photo, status, pack_id, art_style = row
        if status != "failed":
            return state(conn, uid, order_id)
        if had_photo and photo is None:
            raise HTTPException(422, "Добавьте фото снова, чтобы переделать открытку.")
        card_request = uuid4()
        enqueue_in(conn, uid, card_request, brief, photo, pack=str(pack_id) if pack_id else None,
                   art_style=art_style or "")
        conn.execute("UPDATE mini_bundles SET card_request=%s WHERE user_id=%s AND id=%s",
                     (card_request, uid, order_id))
        return state(conn, uid, order_id)


def ready(conn, uid, song_gift):
    row = conn.execute(
        """SELECT b.id,s.label,f.object_key,m.object_prefix,
                  least(s.expires_at,c.expires_at,f.expires_at,m.expires_at)
           FROM mini_bundles b JOIN gifts s ON s.id=b.song_gift_id AND s.user_id=b.user_id
           JOIN card_files f ON f.user_id=b.user_id AND f.request_id=b.card_request
           JOIN gifts c ON c.id=f.gift_id AND c.user_id=b.user_id
           JOIN LATERAL (
               SELECT files.object_prefix,files.expires_at FROM music_jobs j JOIN music_files files USING(task_id)
               WHERE j.user_id=s.user_id AND 'dev-song:'||j.user_id::text||':'||md5(j.clip)=s.delivery_key
                 AND files.expires_at>now() AND files.object_prefix IS NOT NULL
               ORDER BY files.expires_at DESC LIMIT 1
           ) m ON true
           WHERE b.user_id=%s AND s.id=%s AND s.expires_at>now() AND c.expires_at>now()
             AND f.expires_at>now()""", (uid, song_gift),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Комплект ещё готовится или срок хранения истёк.")
    return row


class GuestBundle(BaseModel):
    token: UUID


def media_links(store, object_key, filename, ttl):
    params = {"Bucket": store.bucket, "Key": object_key}
    return {
        "view": store.s3.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl),
        "download": store.s3.generate_presigned_url(
            "get_object", Params={**params, "ResponseContentDisposition": "attachment; filename*=UTF-8''" + quote(filename)},
            ExpiresIn=ttl,
        ),
    }


def register_bundles(app, dsn, owner, store):
    @app.post("/app/api/bundles", status_code=202)
    async def create_bundle(request: Request, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if not enabled(uid):
            raise HTTPException(503, "Создание комплекта сейчас недоступно.")
        raw = await body_bytes(request, MAX_REFERENCE * 4 // 3 + 16_000)
        try:
            item = json.loads(raw)
            order_id, revision = UUID(item["request"]), int(item["revision"])
            welcome = item.get("welcome", False)
            if type(welcome) is not bool:
                raise ValueError
            description = item.get("description", "").strip()
            if len(description) > 1500:
                raise ValueError
            photo = read_reference(item.get("photo"))
            pack = str(UUID(item["pack"])) if item.get("pack") is not None else None
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(422, "Проверьте описание и фото.") from None
        if photo is not None:
            photo = await run_in_threadpool(normalize_reference, photo)
        return await run_in_threadpool(start, dsn, uid, order_id, revision, description, photo, pack,
                                       item.get("art_style", ""), welcome)

    @app.post("/app/api/bundles/{order_id}/retry-card")
    async def redo_failed_card(order_id: UUID, request: Request, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if not enabled(uid):
            raise HTTPException(503, "Создание открытки сейчас недоступно.")
        raw = await body_bytes(request, MAX_REFERENCE * 4 // 3 + 16_000)
        try:
            photo = read_reference(json.loads(raw).get("photo"))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(422, "Не удалось открыть фото.") from None
        if photo is not None:
            photo = await run_in_threadpool(normalize_reference, photo)
        return await run_in_threadpool(retry_card, dsn, uid, order_id, photo)

    @app.get("/app/api/bundles/{order_id}")
    def bundle_state(order_id: UUID, x_max_init_data: str = Header(default="")):
        with psycopg.connect(dsn) as conn:
            return state(conn, owner(x_max_init_data), order_id)

    @app.post("/app/api/bundles/{song_gift}/share")
    def share_bundle(song_gift: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        with psycopg.connect(dsn) as conn:
            record = conn.execute(
                """SELECT id FROM mini_bundles WHERE user_id=%s AND song_gift_id=%s
                   ORDER BY created_at DESC LIMIT 1 FOR UPDATE""", (uid, song_gift),
            ).fetchone()
            media_items = bundle_media(conn, uid, record[0]) if record else None
            if not media_items:
                raise HTTPException(404, "Комплект ещё готовится или срок хранения истёк.")
            replay = conn.execute(
                """UPDATE mini_bundles SET replay_at=now() WHERE user_id=%s AND id=%s
                   AND greatest(replay_at, notified_at, '-infinity'::timestamptz)<now()-interval '60 seconds'
                   RETURNING id""", (uid, record[0]),
            ).fetchone()
            if replay:
                queue_gift_messages(conn, uid, media_items, BUNDLE_FORWARD_HINT)
                record_choice(conn, uid, "share")
        return {"queued": bool(replay)}

    @app.get("/app/podarok/view")
    def guest_page():
        return FileResponse(Path(__file__).with_name("webapp") / "bundle.html", headers={
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' https://*.storage.yandexcloud.net "
            "https://storage.yandexcloud.net; media-src https://*.storage.yandexcloud.net https://storage.yandexcloud.net; "
            "frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        })

    @app.post("/app/api/podarok")
    def guest_assets(cmd: GuestBundle):
        # The capability lives in the URL fragment and POST body, outside access-log paths.
        with psycopg.connect(dsn) as conn:
            row = conn.execute("SELECT user_id,song_gift_id FROM mini_bundles WHERE share_token=%s",
                               (cmd.token,)).fetchone()
            if not row:
                raise HTTPException(404, "Подарок недоступен.")
            _, title, card_key, prefix, expires = ready(conn, *row)
        ttl = min(3600, int(expires.timestamp() - time.time()))
        if ttl <= 0:
            raise HTTPException(404, "Срок хранения подарка истёк.")
        return JSONResponse({
            "title": title,
            "card": media_links(store, card_key, "Открытка.jpg", ttl),
            "tracks": [media_links(store, f"{prefix}/{i}.mp3", f"Исполнение {i + 1}.mp3", ttl)
                       for i in range(2)],
        }, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
