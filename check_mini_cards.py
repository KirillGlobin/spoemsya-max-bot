"""Card JPG, idempotency, privacy and library checks with stubbed storage and MAX."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from imageio_ffmpeg import get_ffmpeg_exe
import subprocess

from check_dev import ROOT, postgres
from max_gifts.mini_cards import clean_jpeg, register_cards


class Storage:
    bucket = "test"

    def __init__(self):
        self.s3 = self
        self.objects = {}

    def put_object(self, *, Bucket, Key, Body, ContentType):
        assert Bucket == self.bucket and ContentType == "image/jpeg"
        self.objects[Key] = Body

    def generate_presigned_url(self, action, *, Params, ExpiresIn):
        assert action == "get_object" and Params["Key"] in self.objects and ExpiresIn == 300
        return "https://example.test/card"


def exercise(dsn):
    store = Storage()
    app = FastAPI()

    def owner(init):
        identities = {"test": 13, "other": 14}
        if init not in identities:
            raise HTTPException(401)
        return identities[init]

    register_cards(app, dsn, owner, "fake", store)
    source = subprocess.check_output([
        get_ffmpeg_exe(), "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=purple:s=144x144",
        "-frames:v", "1", "-threads", "1", "-f", "mjpeg", "pipe:1",
    ])
    assert clean_jpeg(source).startswith(b"\xff\xd8")
    headers = {"X-Max-Init-Data": "test", "Content-Type": "image/jpeg", "X-Card-Title": "Test",
               "X-Card-Request": str(uuid4())}
    with TestClient(app) as client, patch("max_gifts.mini_cards.upload_image", return_value="card-test") as upload:
        path = "/app/api/cards"
        assert client.post(path, headers={**headers, "X-Max-Init-Data": ""}, content=source).status_code == 401
        assert client.post(path, headers=headers, content=source + b"x"*1_500_001).status_code == 413
        first = client.post(path, headers=headers, content=source).raise_for_status().json()
        assert client.post(path, headers=headers, content=source).raise_for_status().json() == first
        upload.assert_called_once()
        file = path + f"/{first['gift']}/file"
        assert client.get(file, headers={**headers, "X-Max-Init-Data": "other"}).status_code == 404
        assert client.get(file, headers=headers).raise_for_status().json()["filename"] == "Test.jpg"
    with psycopg.connect(dsn) as db:
        assert db.execute("SELECT count(*) FROM outbox WHERE user_id=13").fetchone() == (3,)
    print("PASS postcard JPG, idempotent storage, library and owner isolation")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/".venv") as directory:
        with postgres(Path(directory)) as dsn, psycopg.connect(dsn, autocommit=True) as db:
            for path in sorted((ROOT/"db").glob("*.sql")):
                db.execute(path.read_text(encoding="utf-8"))
            exercise(dsn)
