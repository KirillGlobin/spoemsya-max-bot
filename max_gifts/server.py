import json
import os
from hmac import compare_digest

import psycopg
from fastapi import FastAPI, Header, HTTPException
from psycopg.types.json import Jsonb

from .chat_navigation import navigation_message, navigation_only
from .dialog import Draft, screen, transition
from .events import parse_event
from .jobs import LimitReached, services


def create_app(service_factory=None):
    env = os.environ["APP_ENV"]
    if env not in {"dev", "prod"}:
        raise RuntimeError("APP_ENV must be dev or prod")
    secret = os.environ["MAX_WEBHOOK_SECRET"]
    if len(secret) < 24:
        raise RuntimeError("MAX_WEBHOOK_SECRET must contain at least 24 characters")
    dsn = os.environ["DATABASE_URL"]
    samples = json.loads(os.getenv("MAX_SAMPLES_JSON") or "{}")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def health():
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    @app.post("/hooks/max")
    def webhook(update: dict, x_max_bot_api_secret: str = Header(default="")):
        if not compare_digest(secret.encode(), x_max_bot_api_secret.encode()):
            raise HTTPException(status_code=403)
        event = parse_event(update)
        if event is None:
            return {"ok": True}
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            accepted = conn.execute(
                "INSERT INTO inbox (event_key) VALUES (%s) ON CONFLICT DO NOTHING RETURNING event_key",
                (event.key,),
            ).fetchone()
            if accepted:
                first_visit = conn.execute(
                    "INSERT INTO users (user_id) VALUES (%s) ON CONFLICT (user_id)"
                    " DO UPDATE SET last_seen_at=GREATEST(users.last_seen_at, EXCLUDED.last_seen_at),"
                    " first_seen_at=LEAST(users.first_seen_at, EXCLUDED.first_seen_at) RETURNING first_seen_at=now()",
                    (event.user_id,),
                ).fetchone()[0]
                if navigation_only():
                    from .card_creation import enabled
                    conn.execute(
                        "INSERT INTO outbox(user_id,body) VALUES(%s,%s)",
                        (event.user_id, Jsonb(navigation_message(move=bool(event.text or event.audio),
                            welcome=first_visit and enabled(event.user_id) and os.getenv("MUSIC_ENABLED") == "1"))),
                    )
                    return {"ok": True}
                conn.execute(
                    "INSERT INTO drafts (user_id, stage, revision) VALUES (%s, 'menu', 0)"
                    " ON CONFLICT DO NOTHING",
                    (event.user_id,),
                )
                row = conn.execute(
                    "SELECT stage, revision, history, style, data FROM drafts WHERE user_id=%s FOR UPDATE",
                    (event.user_id,),
                ).fetchone()
                current = Draft(*row)
                gifts = []
                if (
                    current.stage in {"gifts", "gift"}
                    or event.action.endswith((":gifts", ":cards"))
                    or "gifts" in current.data.get("back", [])
                ):
                    rows = conn.execute(
                        "SELECT id,label,assets,expires_at::date FROM gifts "
                        "WHERE user_id=%s AND expires_at>now() ORDER BY id DESC",
                        (event.user_id,),
                    ).fetchall()
                    gifts = [
                        dict(
                            assets,
                            id=i,
                            label=label,
                            expires=expiry.strftime("%d.%m.%Y"),
                        )
                        for i, label, assets, expiry in rows
                    ]
                try:
                    updated, bodies = transition(
                        current,
                        text=event.text,
                        audio=event.audio,
                        action=event.action,
                        gifts=gifts,
                        samples=samples,
                        services=service_factory(conn, event.user_id)
                        if service_factory
                        else services(conn, event.user_id),
                    )
                except LimitReached as exc:
                    updated, bodies = (
                        current,
                        [
                            screen(
                                current,
                                gifts,
                                samples,
                                str(exc)
                                or "Лимит генераций за 24 часа исчерпан. Черновик сохранён, попробуйте позже.",
                            )
                        ],
                    )
                if updated != current:
                    conn.execute(
                        "UPDATE drafts SET stage=%s, revision=%s, history=%s, style=%s, data=%s,"
                        " updated_at=now() WHERE user_id=%s",
                        (
                            updated.stage,
                            updated.revision,
                            updated.history,
                            updated.style,
                            Jsonb(updated.data),
                            event.user_id,
                        ),
                    )
                for body in bodies:
                    if (event.text or event.audio) and any(
                        a.get("type") == "inline_keyboard" for a in body.get("attachments", [])
                    ):
                        body["_move_screen"] = True
                    conn.execute(
                        "INSERT INTO outbox (user_id, body) VALUES (%s, %s)",
                        (event.user_id, Jsonb(body)),
                    )
        return {"ok": True}

    if env == "dev" and os.getenv("MINIAPP_ENABLED") == "1":
        from .miniapp import register
        register(app, dsn, os.environ["MAX_BOT_TOKEN"])

    return app
