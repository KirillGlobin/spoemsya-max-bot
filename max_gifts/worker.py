"""Send queued MAX messages. Run a single worker until claims use leases."""
import json
from io import BytesIO
import logging
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg

API_URL = "https://platform-api2.max.ru/messages"
log = logging.getLogger(__name__)


def deliver(user_id, body, token, mid=None):
    target = {"message_id": mid} if mid else {"user_id": user_id}
    request = Request(
        f"{API_URL}?{urlencode(target)}",
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={"Authorization": token, "Content-Type": "application/json"},
        method="PUT" if mid else "POST",
    )
    with urlopen(request, timeout=8) as response:
        result = json.load(response)
    if mid:
        return result.get("success") is True
    return (result.get("message") or {}).get("body", {}).get("mid")


def deliver_screen(conn, user_id, body, token):
    row = conn.execute(
        """SELECT screen_mid FROM users WHERE user_id=%s
        AND screen_sent_at > now()-interval '7 days' FOR UPDATE""", (user_id,),
    ).fetchone()
    previous = row[0] if row else None
    move = body.pop("_move_screen", False)
    if previous and not move:
        try:
            if deliver(user_id, body, token, mid=previous):
                return
        except HTTPError as exc:
            detail = exc.read(4096) if exc.code == 400 else b""
            if exc.code == 400:
                exc.fp = BytesIO(detail)
            if exc.code not in (403, 404) and not any(
                code in detail for code in (b"message.not.found", b"message.edit", b"message.too.old")
            ):
                raise
    mid = deliver(user_id, body, token)
    if mid:
        conn.execute(
            "UPDATE users SET screen_mid=%s,screen_sent_at=now() WHERE user_id=%s", (mid, user_id),
        )
        if previous and previous != mid:
            request = Request(
                f"{API_URL}?{urlencode({'message_id': previous})}",
                headers={"Authorization": token},
                method="DELETE",
            )
            try:
                with urlopen(request, timeout=5) as response:
                    if not json.load(response).get("success"):
                        log.warning("MAX did not remove the previous screen")
            except (URLError, TimeoutError, ValueError):
                log.warning("MAX could not remove the previous screen")


def dispatch_one(dsn, token, sender=deliver):
    with psycopg.connect(dsn, connect_timeout=3) as conn:
        row = conn.execute(
            """
            SELECT id, user_id, body, attempts FROM outbox AS pending
            WHERE sent_at IS NULL AND failed_at IS NULL AND next_attempt <= now()
            AND NOT EXISTS (
                SELECT 1 FROM outbox AS earlier
                WHERE earlier.user_id = pending.user_id AND earlier.id < pending.id
                AND earlier.sent_at IS NULL AND earlier.failed_at IS NULL
            )
            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED
            """
        ).fetchone()
        if row:
            message_id, user_id, body, attempts = row
            try:
                if sender is deliver and any(
                    a.get("type") == "inline_keyboard" for a in body.get("attachments", [])
                ):
                    deliver_screen(conn, user_id, body, token)
                else:
                    body.pop("_move_screen", None)
                    sender(user_id, body, token)
            except (URLError, TimeoutError) as exc:
                permanent = isinstance(exc, HTTPError) and 400 <= exc.code < 500 and exc.code != 429
                if isinstance(exc, HTTPError) and exc.code == 400:
                    permanent = b"attachment.not.ready" not in exc.read(4096)
                if permanent or attempts >= 6:
                    conn.execute("UPDATE outbox SET failed_at=now(), attempts=attempts+1 WHERE id=%s",
                                 (message_id,))
                    log.error("MAX delivery failed for outbox record %s", message_id)
                else:
                    delay = min(300, 5 * 2 ** attempts)
                    conn.execute(
                        "UPDATE outbox SET attempts=attempts+1,"
                        " next_attempt=now()+make_interval(secs => %s) WHERE id=%s",
                        (delay, message_id),
                    )
            else:
                conn.execute("UPDATE outbox SET sent_at=now() WHERE id=%s", (message_id,))
    return row is not None


def run():
    dsn = os.environ["DATABASE_URL"]
    token = os.environ["MAX_BOT_TOKEN"]
    if not token.strip():
        raise RuntimeError("MAX_BOT_TOKEN must be set")
    while True:
        try:
            sent = dispatch_one(dsn, token)
        except psycopg.OperationalError:
            log.warning("Database unavailable, retrying")
            time.sleep(5)
            continue
        time.sleep(0.6 if sent else 1.0)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
