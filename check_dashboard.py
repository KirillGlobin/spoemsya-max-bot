from check_dev import postgres,ROOT
from pathlib import Path
from tempfile import TemporaryDirectory
import psycopg
from fastapi import FastAPI
from fastapi.testclient import TestClient
from max_gifts.dashboard import register_dashboard
from max_gifts.analytics import visit
with TemporaryDirectory(dir=ROOT/".venv") as tmp, postgres(Path(tmp)) as dsn:
    with psycopg.connect(dsn,autocommit=True) as db:
        for path in sorted((ROOT/"db").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))
        db.execute("INSERT INTO mini_admin(user_id) VALUES(1)")
        app=FastAPI()
        register_dashboard(app,dsn,int)
        client=TestClient(app,base_url="https://testserver")
        p="/app/admin/"
        assert client.get(p+"data").status_code==401
        assert client.post(p+"code",headers={"X-Max-Init-Data":"2"}).status_code==403
        code=client.post(p+"code",headers={"X-Max-Init-Data":"1"}).json()["code"]
        assert client.post(p+"login",headers={"X-Access":code}).status_code==200
        assert client.post(p+"login",headers={"X-Access":code}).status_code==401
        client.post(p+"campaign",json=dict(tag="test",title="Demo",spend=100),headers={"X-Admin":"1"}).raise_for_status()
        visit(db,2,"ad_test")
        assert client.get(p+"data").json()["people"][0]["source"]=="ad_test"
        client.post(p+"logout")
        assert client.get(p+"data").status_code==401
        print("PASS login/access/report/attribution/logout")