"""Isolated Windows DEV integration check. Only loopback, no external messages."""

import os
import secrets
import socket
import ssl
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError

import httpx
import psycopg
import trustme
import uvicorn

from check_ai import check_ai
from max_gifts.gifts import issue_gift
from max_gifts.server import create_app
from max_gifts.worker import dispatch_one

ROOT = Path(__file__).resolve().parent
BIN = ROOT / ".venv/pg/node_modules/@embedded-postgres/windows-x64/native/bin"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def postgres(tmp):
    port = free_port()
    data = tmp / "data"
    password = secrets.token_hex(24)
    password_file = tmp / "pw"
    password_file.write_text(password + "\n", encoding="ascii")
    subprocess.run(
        [
            BIN / "initdb.exe",
            "-D",
            data,
            "-U",
            "dev",
            "-A",
            "scram-sha-256",
            "--pwfile",
            password_file,
            "--locale=C",
            "-E",
            "UTF8",
            "--no-sync",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    password_file.unlink()
    ctl = [BIN / "pg_ctl.exe", "-D", data, "-w"]
    subprocess.run(
        [*ctl, "-l", tmp / "pg.log", "-o", f"-h 127.0.0.1 -p {port}", "start"],
        check=True,
    )
    try:
        yield f"postgresql://dev:{password}@127.0.0.1:{port}/postgres"
    finally:
        subprocess.run([*ctl, "stop", "-m", "fast"], check=True)


@contextmanager
def api(tmp, tls):
    port = free_port()
    config = uvicorn.Config(
        create_app(),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        ssl_certfile=str(tmp / "local.crt"),
        ssl_keyfile=str(tmp / "local.key"),
    )
    server = uvicorn.Server(config)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(server.run)
        try:
            with httpx.Client(
                base_url=f"https://127.0.0.1:{port}", verify=tls, trust_env=False
            ) as client:
                for _ in range(100):
                    if server.started:
                        break
                    if future.done():
                        future.result()
                    time.sleep(0.05)
                client.get("/health").raise_for_status()
                yield client
        finally:
            server.should_exit = True
            future.result(timeout=10)


def exercise(tmp, dsn):
    ca = trustme.CA()
    cert = ca.issue_cert("127.0.0.1")
    cert.cert_chain_pems[0].write_to_path(tmp / "local.crt")
    cert.private_key_pem.write_to_path(tmp / "local.key")
    tls = ssl.create_default_context()
    ca.configure_trust(tls)
    secret = secrets.token_hex(24)
    os.environ.update(APP_ENV="dev", DATABASE_URL=dsn, MAX_WEBHOOK_SECRET=secret)
    headers = {"X-Max-Bot-Api-Secret": secret}
    message = {"recipient": {"chat_type": "dialog"}}
    user = {"user_id": 11}

    def callback(key, action):
        return {
            "update_type": "message_callback",
            "message": message,
            "callback": {"callback_id": key, "user": user, "payload": action},
        }

    def post(event):
        client.post("/hooks/max", headers=headers, json=event).raise_for_status()

    with psycopg.connect(dsn, autocommit=True) as db:
        for path in sorted((ROOT / "db").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))
        migration = (ROOT / "db/006.sql").read_text(encoding="utf-8")
        with db.transaction() as tx:
            db.execute("INSERT INTO drafts(user_id,stage,revision) VALUES(99,'menu',0)")
            db.execute("INSERT INTO inbox(event_key) VALUES('bot_started:99:1')")
            db.execute(migration)
            db.execute(migration)
            assert db.execute("SELECT user_id FROM users").fetchall() == [(99,)]
            raise psycopg.Rollback(tx)
        os.environ["AI_ENABLED"] = "0"
        with api(tmp, tls) as client:
            assert client.post("/hooks/max", json={}).status_code == 403
            post({"update_type": "bot_started", "timestamp": 1, "user": user})
            activity = "SELECT first_seen_at,last_seen_at FROM users WHERE user_id=11"
            first, last = db.execute(activity).fetchone()
            assert first == last
            post(callback("1", "1:new"))
            story = {
                "update_type": "message_created",
                "message": {
                    **message,
                    "sender": user,
                    "body": {"mid": "abc", "text": "Юбилей мамы Светы"},
                },
            }
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(post, [story] * 4))
            assert db.execute("SELECT count(*) FROM outbox").fetchone() == (3,)
            seen = db.execute(activity).fetchone()
            assert seen[0] == first and seen[1] > last
            post(story)
            assert db.execute(activity).fetchone() == seen
            post(callback("mood", "3:pick.warm"))
            post(callback("2", "4:pick.ballad"))
        with api(tmp, tls) as client:
            post(callback("3", "3:pick.pop"))
            post(callback("4", "3:pick.rock"))
            post(
                {"update_type": "bot_started", "timestamp": 2, "user": {"user_id": 22}}
            )
        assert db.execute(
            "SELECT history, style FROM drafts WHERE user_id=11"
        ).fetchone() == ("Юбилей мамы Светы", "ballad")
        assert db.execute("SELECT history FROM drafts WHERE user_id=22").fetchone() == (
            "",
        )
        assert db.execute("SELECT user_id FROM users ORDER BY 1").fetchall() == [(11,), (22,)]
        assert db.execute(activity).fetchone()[0] == first
        print("PASS: user migration, activity, deduplication and restart")
        delivered = []

        def capture(uid, body, token):
            delivered.append((uid, body["text"]))

        def unavailable(*args):
            raise URLError("transient")

        dispatch_one(dsn, "", unavailable)
        dispatch_one(dsn, "", capture)
        assert delivered[0][0] == 22
        assert not dispatch_one(dsn, "", capture)
        db.execute("UPDATE outbox SET next_attempt=now() WHERE attempts=1")
        while dispatch_one(dsn, "", capture):
            pass
        assert len(delivered) == 6 and "баллада" in delivered[-1][1], delivered
        assets = {
            "audio1": "one",
            "audio2": "two",
            "image": "jpg",
            "mp31": "first",
            "mp32": "second",
        }
        with db.transaction():
            assert issue_gift(db, 11, "order.1", "Для мамы", assets)
            assert not issue_gift(db, 11, "order.1", "Для мамы", assets)
            assert issue_gift(db, 22, "order.2", "Чужой подарок", assets)
            assert issue_gift(db, 11, "order.3", "Старый подарок", {"image": "old"})
            db.execute("UPDATE gifts SET expires_at=now() WHERE delivery_key='order.3'")
        assert db.execute(
            "SELECT count(*) FROM outbox WHERE user_id=11 AND sent_at IS NULL"
        ).fetchone() == (8,)
        with api(tmp, tls) as client:

            def click(action):
                rev = db.execute(
                    "SELECT revision FROM drafts WHERE user_id=11"
                ).fetchone()[0]
                post(callback(secrets.token_hex(8), f"{rev}:{action}"))
                return db.execute(
                    "SELECT body FROM outbox WHERE user_id=11 ORDER BY id DESC LIMIT 1"
                ).fetchone()[0]

            click("menu")
            listing = str(click("gifts"))
            assert (
                "Для мамы" in listing
                and "Чужой" not in listing
                and "Старый" not in listing
            )
            assert "Скачать" not in str(click("gift.2"))
            assert "Скачать" in str(click("gift.1"))
            click("file.mp32")
            assert db.execute(
                "SELECT body FROM outbox WHERE user_id=11 ORDER BY id DESC OFFSET 1 LIMIT 1"
            ).fetchone()[0] == {
                "attachments": [{"type": "file", "payload": {"token": "second"}}]
            }
            click("menu")
            assert "Юбилей мамы" in click("resume")["text"]
            check_ai(db, dsn, post, click, user, message)
        print("PASS: delivery, expiry, owner isolation, resume")
        print(
            "PASS: HTTPS, webhook authentication, concurrent replay, restart, stale button, isolation, delivery order and retry"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT / ".venv") as directory:
        tmp = Path(directory)
        with postgres(tmp) as url:
            exercise(tmp, url)
