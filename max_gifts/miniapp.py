"""DEV library for the MAX WebApp. All song operations are scoped to signed MAX data."""
import json
import time
from dataclasses import replace
from hmac import compare_digest, digest
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qsl, quote

import psycopg
from fastapi import Header, HTTPException
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from .dialog import LimitReached, media, transition
from .jobs import current, services
from .mini_creation import register_creation
from .mini_cards import register_cards
from .card_creation import register_card_creation
from .mini_bundles import register_bundles
from .storage import Songs
from .worker import deliver
from .analytics import register_analytics, record_choice


def authenticated_user(init_data, token, now):
    if not init_data or len(init_data) > 8192:
        raise HTTPException(401, "Откройте библиотеку из MAX.")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=24)
        fields = dict(pairs)
        if len(pairs) != len(fields):
            raise ValueError
        signature = fields.pop("hash")
        check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        key = digest(b"WebAppData", token.encode(), "sha256")
        if not compare_digest(digest(key, check.encode(), "sha256").hex(), signature):
            raise ValueError
        if not -60 <= now - int(fields["auth_date"]) <= 3600:
            raise ValueError
        uid = json.loads(fields["user"])["id"]
        if type(uid) is not int or uid <= 0:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Откройте библиотеку заново из MAX.") from None
    return uid


class Revision(BaseModel):
    feedback: str
    revision: int


def register(app, dsn, token):
    root = Path(__file__).with_name("webapp")
    store = Songs()

    @app.get("/app/")
    def page():
        return FileResponse(root / "index.html", headers={
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; script-src 'self' https://st.max.ru; img-src 'self' https://*.storage.yandexcloud.net https://storage.yandexcloud.net; media-src 'self' blob: https://*.storage.yandexcloud.net https://storage.yandexcloud.net; object-src 'none'; base-uri 'none'",
        })

    @app.get("/app/{name}")
    def static(name: str):
        if name not in ("app.js", "home.js", "story0.webp", "story1.webp", "story2.webp", "story3.webp",
                        "example0.mp3", "example1.mp3", "example2.mp3", "create.js", "cards.js", "style.css", "bird.png", "bundle.js", "stats.js", "admin.js"):
            raise HTTPException(404)
        return FileResponse(root / name)

    def owner(init_data):
        return authenticated_user(init_data, token, time.time())

    from .dashboard import register_dashboard
    register_dashboard(app, dsn, owner)
    register_analytics(app, dsn, owner)
    register_creation(app, dsn, owner)
    register_cards(app, dsn, owner, token, store)
    register_card_creation(app, dsn, owner)
    register_bundles(app, dsn, owner, store)

    def song(conn, uid, gift_id):
        row = conn.execute(
            """SELECT label,assets,expires_at,delivery_key FROM gifts
               WHERE id=%s AND user_id=%s AND expires_at>now() AND assets ? 'audio1'""",
            (gift_id, uid),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Песня не найдена или срок хранения истёк.")
        return row

    @app.get("/app/api/songs")
    def list_songs(x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        with psycopg.connect(dsn) as conn:
            rows = conn.execute(
                """SELECT g.id,g.label,g.expires_at,g.assets ? 'song',
                        (SELECT f.gift_id FROM mini_bundles b JOIN card_files f
                         ON f.user_id=b.user_id AND f.request_id=b.card_request
                         WHERE b.user_id=g.user_id AND b.song_gift_id=g.id AND f.expires_at>now()
                         ORDER BY b.created_at DESC LIMIT 1)
                   FROM gifts g WHERE g.user_id=%s AND g.expires_at>now() AND g.assets ? 'audio1'
                   ORDER BY g.id DESC""", (uid,)
            ).fetchall()
            cards = conn.execute(
                """SELECT g.id,g.label,g.expires_at,f.gift_id IS NOT NULL,p.remaining FROM gifts g
                   LEFT JOIN card_files f ON f.gift_id=g.id AND f.user_id=g.user_id AND f.expires_at>now()
                   LEFT JOIN card_creation_jobs j ON j.user_id=g.user_id AND j.request_id=f.request_id
                   LEFT JOIN card_packs p ON p.user_id=g.user_id AND p.id=j.pack_id
                   WHERE g.user_id=%s AND g.expires_at>now() AND g.assets ? 'image'
                   AND NOT g.assets ? 'audio1' ORDER BY g.id DESC""", (uid,)
            ).fetchall()
            active = conn.execute("SELECT revision FROM drafts WHERE user_id=%s", (uid,)).fetchone()
        return dict(revision=active[0] if active else None,
                    cards=[dict(id=i, title=label, expires=expiry.date().isoformat(), can_revise=can,
                                pack_remaining=remaining)
                           for i, label, expiry, can, remaining in cards],
                    songs=[dict(id=i, title=label, expires=expiry.date().isoformat(), can_revise=can, card=card)
                           for i, label, expiry, can, card in rows])

    @app.get("/app/api/gifts/{gift_id}/brief")
    def gift_brief(gift_id: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        with psycopg.connect(dsn) as conn:
            row = conn.execute(
                """SELECT coalesce(g.assets->'song'->>'history', f.brief, g.label) FROM gifts g
                   LEFT JOIN card_files f ON f.gift_id=g.id AND f.user_id=g.user_id
                   WHERE g.user_id=%s AND g.id=%s AND g.expires_at>now()""", (uid, gift_id),
            ).fetchone()
        if not row:
            raise HTTPException(404, "Подарок недоступен.")
        return {"brief": row[0]}

    @app.get("/app/api/songs/{gift_id}/track/{track}")
    def track_link(gift_id: int, track: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if track not in (1, 2):
            raise HTTPException(404)
        with psycopg.connect(dsn) as conn:
            label, _, expires, delivery_key = song(conn, uid, gift_id)
            row = conn.execute(
                """SELECT f.object_prefix,f.expires_at FROM music_jobs j JOIN music_files f USING(task_id)
                   WHERE j.user_id=%s AND 'dev-song:'||j.user_id::text||':'||md5(j.clip)=%s
                   AND f.expires_at>now() AND f.object_prefix IS NOT NULL LIMIT 1""",
                (uid, delivery_key)
            ).fetchone()
        if row is None:
            raise HTTPException(404, "MP3 пока недоступен. Запись можно открыть в чате.")
        prefix, file_expiry = row
        ttl = min(300, int(min(expires, file_expiry).timestamp() - time.time()))
        if ttl <= 0:
            raise HTTPException(404, "Срок хранения истёк.")
        filename = f"{label} - исполнение {track}.mp3"
        params = dict(Bucket=store.bucket, Key=f"{prefix}/{track - 1}.mp3")
        play = store.s3.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)
        download = store.s3.generate_presigned_url(
            "get_object", Params={**params, "ResponseContentDisposition": "attachment; filename*=UTF-8''" + quote(filename)},
            ExpiresIn=ttl,
        )
        return dict(play=play, download=download, filename=filename)

    @app.post("/app/api/songs/{gift_id}/share/{track}")
    def share(gift_id: int, track: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        if track not in (1, 2):
            raise HTTPException(404)
        with psycopg.connect(dsn) as conn:
            label, assets, _, _ = song(conn, uid, gift_id)
        audio = assets.get(f"audio{track}")
        if not audio:
            raise HTTPException(404, "Запись недоступна.")
        try:
            mid = deliver(uid, {"attachments": [media("audio", audio)]}, token)
        except (URLError, TimeoutError):
            raise HTTPException(502, "MAX не принял запись. Попробуйте позже.") from None
        if not mid:
            raise HTTPException(502, "MAX не вернул запись. Откройте чат с ботом.")
        with psycopg.connect(dsn) as conn:
            record_choice(conn, uid, "share")
        return dict(mid=mid, chatType="DIALOG")

    @app.post("/app/api/songs/{gift_id}/revision")
    def revise(gift_id: int, request: Revision, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        feedback = request.feedback.strip()
        if not 3 <= len(feedback) <= 400 or feedback.startswith("/"):
            raise HTTPException(422, "Опишите правку в 3–400 знаках.")
        with psycopg.connect(dsn) as conn:
            label, assets, _, _ = song(conn, uid, gift_id)
            draft = current(conn, uid)
            if draft.revision != request.revision:
                raise HTTPException(409, "Черновик изменился. Обновите список песен.")
            if draft.stage not in {"menu", "gift", "gifts", "checkout"} or draft.data.get("resume") not in (None, "checkout"):
                raise HTTPException(409, "Сначала завершите текущую песню в чате.")
            actions = services(conn, uid)
            if "song" not in actions or "song" not in assets:
                raise HTTPException(409, "Переделка этой песни недоступна.")
            gift = dict(assets, id=gift_id, label=label, expires="")
            card = replace(draft, stage="gift", data={**draft.data, "gift": gift_id, "back": []})
            editing, _ = transition(card, action=f"{card.revision}:revise_gift", gifts=[gift], services=actions)
            if editing.stage != "song_feedback":
                raise HTTPException(409, "Переделка этой песни недоступна.")
            try:
                pending, bodies = transition(editing, text=feedback, services=actions)
            except LimitReached as exc:
                raise HTTPException(429, str(exc) or "Лимит переделок исчерпан. Попробуйте позже.") from None
            if pending.stage != "waiting":
                raise HTTPException(422, "Уточните пожелание к переделке.")
            conn.execute(
                """UPDATE drafts SET stage=%s, revision=%s, history=%s, style=%s, data=%s, updated_at=now()
                   WHERE user_id=%s""",
                (pending.stage, pending.revision, pending.history, pending.style, Jsonb(pending.data), uid),
            )
            for body in bodies:
                conn.execute("INSERT INTO outbox(user_id,body) VALUES(%s,%s)", (uid, Jsonb(body)))
        return {"revision": pending.revision}
