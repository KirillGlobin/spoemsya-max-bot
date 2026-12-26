"""Called by trusted fulfilment after payment verification, or by the free card worker."""

from psycopg.types.json import Jsonb

from .chat_navigation import navigation_only
from .dialog import media


BUNDLE_FORWARD_HINT = "Чтобы переслать комплект, удержите файл → «Выбрать» → отметьте все три → ↗."


def issue_gift(conn, user_id, delivery_key, label, assets, *, notify=True):
    """Store and enqueue once in the caller's transaction. Keys identify an order version."""
    song = {"audio1", "audio2", "mp31", "mp32", "image"}
    if set(assets) not in (song, {"image"}) or not all(
        isinstance(t, str) and t.strip() for t in assets.values()
    ):
        raise ValueError("Incomplete MAX assets")
    if not delivery_key or not 1 <= len(label) <= 80:
        raise ValueError("Missing delivery key or invalid label")
    row = conn.execute(
        "INSERT INTO gifts(user_id,delivery_key,label,assets) VALUES (%s,%s,%s,%s)"
        " ON CONFLICT(delivery_key) DO NOTHING RETURNING id",
        (user_id, delivery_key, label, Jsonb(assets)),
    ).fetchone()
    if not row:
        return False
    if not notify:
        return True
    if navigation_only():
        audio = "audio1" in assets
        caption = "🎵 Песня готова! Ниже два исполнения. Пусть она порадует близкого." if audio else (
            "💌 Открытка готова! Надеемся, она подарит улыбку."
        )
        media_items = [("audio", assets["audio1"]), ("audio", assets["audio2"])] if audio else []
        if "image" in assets:
            media_items.append(("image", assets["image"]))
        queue_gift_messages(conn, user_id, media_items, caption)
        return True
    section = "Мои песни" if "audio1" in assets else "Мои открытки"
    messages = [{"text": f"Готово! {label} · №{row[0]}"}]
    if "audio1" in assets:
        for i in ("1", "2"):
            messages.append(
                {
                    "text": "Исполнение " + i,
                    "attachments": [media("audio", assets["audio" + i])],
                }
            )
    messages.append({"attachments": [media("image", assets["image"])]})
    messages.append(
        {
            "text": "Сохраните подарок или перешлите сообщение близкому человеку. "
            f"Повторно получить файлы можно в течение 30 дней через /menu → {section}."
        }
    )
    for body in messages:
        conn.execute(
            "INSERT INTO outbox (user_id, body) VALUES (%s, %s)", (user_id, Jsonb(body))
        )
    return True


def queue_gift_messages(conn, uid, media_items, caption=None):
    if caption:
        conn.execute("INSERT INTO outbox(user_id,body) VALUES(%s,%s)", (uid, Jsonb({"text": caption})))
    for kind, token in media_items:
        conn.execute("INSERT INTO outbox(user_id,body) VALUES(%s,%s)",
                     (uid, Jsonb({"attachments": [media(kind, token)]})))


def bundle_media(conn, uid, order_id):
    row = conn.execute(
        """SELECT c.assets->>'image',s.assets->>'audio1',s.assets->>'audio2'
           FROM mini_bundles b JOIN gifts s ON s.id=b.song_gift_id AND s.user_id=b.user_id
           JOIN card_files f ON f.user_id=b.user_id AND f.request_id=b.card_request
           JOIN gifts c ON c.id=f.gift_id AND c.user_id=b.user_id
           WHERE b.user_id=%s AND b.id=%s AND least(s.expires_at,f.expires_at,c.expires_at)>now()""",
        (uid, order_id),
    ).fetchone()
    if not row or not all(row):
        return None
    return list(zip(("image", "audio", "audio"), row, strict=True))


def queue_bundle_result(conn, uid, order_id):
    # Lock before reading either result so workers completing together cannot miss each other.
    order = conn.execute("SELECT notified_at FROM mini_bundles WHERE user_id=%s AND id=%s FOR UPDATE",
                         (uid, order_id)).fetchone()
    if not order or order[0]:
        return
    items = bundle_media(conn, uid, order_id)
    if items:
        claimed = conn.execute(
            """UPDATE users SET welcome_completed_at=now() WHERE user_id=%s AND welcome_bundle_id=%s
               AND welcome_completed_at IS NULL RETURNING user_id""", (uid, order_id),
        ).fetchone()
        heading = "🎁 Ваш первый бесплатный комплект готов!" if claimed else "🎁 Ваш комплект готов!"
        queue_gift_messages(conn, uid, items, heading + "\n" + BUNDLE_FORWARD_HINT)
        conn.execute("UPDATE mini_bundles SET notified_at=now() WHERE user_id=%s AND id=%s", (uid, order_id))
