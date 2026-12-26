"""Owner-only analytics against isolated PostgreSQL, no MAX or provider calls."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs

import psycopg
from fastapi import FastAPI
from fastapi.testclient import TestClient

from check_dev import ROOT, postgres
from max_gifts.analytics import register_analytics, record_choice


with TemporaryDirectory(dir=ROOT/".venv") as tmp, postgres(Path(tmp)) as dsn:
    with psycopg.connect(dsn, autocommit=True) as db:
        for path in sorted((ROOT/"db").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))
        app = FastAPI()
        register_analytics(app, dsn, lambda data: int(parse_qs(data)["id"][0]))
        client = TestClient(app, headers={"X-Max-Init-Data":"id=1&start_param=create"})
        other = TestClient(app, headers={"X-Max-Init-Data":"id=2&start_param=gifts"})
        path = "/app/api/analytics"
        def stats(query=""):
            return client.get(path + query).raise_for_status().json()

        assert client.get(path).status_code == 403
        code = "x" * 24
        db.execute("INSERT INTO mini_admin(invite_hash,expires_at) VALUES(%s,now()+interval '1 hour')",
                   (sha256(code.encode()).hexdigest(),))
        assert client.post(path+"/claim", json={"code":"y"*24}).status_code == 403
        assert client.post(path+"/claim", json={"code":code}).status_code == 200
        assert other.post(path+"/claim", json={"code":code}).status_code == 403
        assert other.get(path).status_code == 403
        assert client.post("/app/api/visit").json()["admin"]
        assert stats()["visitors"] == 0
        assert stats("?include_admin=true")["visitors"] == 1
        for _ in range(2):
            assert not other.post("/app/api/visit").json()["admin"]
        db.execute("INSERT INTO users(user_id,welcome_reserved_at) VALUES(2,now())")
        record_choice(db, 2, "card")
        assert stats()["started"] == 1 and not stats()["ready"]
        db.execute("UPDATE users SET welcome_completed_at=now() WHERE user_id=2")
        other.post("/app/api/visit").raise_for_status()
        assert stats()["returned"] == stats()["chosen"] == 0
        db.execute("UPDATE users SET welcome_completed_at=now()-interval '31 min' WHERE user_id=2")
        db.execute("UPDATE mini_choices SET chosen_at=now()-interval '1 hour'")
        other.post("/app/api/visit").raise_for_status()
        for kind in ("pair","pair","pack","share"):
            record_choice(db, 2, kind)
        result = stats()
        assert all(result[key]==1 for key in ("visitors","started","ready","shared","returned","chosen",
                                              "returning_choices","pair","pack","gifts_entry"))
        assert not result["card"] and not result["song"]
        db.execute("UPDATE mini_visitors SET first_open=now()-interval '9 days' WHERE user_id=2")
        assert stats("?days=7")["visitors"] == 0 and stats("?days=30")["visitors"] == 1
        assert client.get(path+"?days=-1").status_code == 422
print("PASS: analytics ownership, deduplication, gift funnel, returns, choices and periods")
