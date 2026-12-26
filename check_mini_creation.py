"""Mini-app wizard with PostgreSQL and stubbed speech/music providers."""
import io
import json
import os
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from check_dev import ROOT, postgres
from max_gifts.jobs import process
from max_gifts.mini_creation import register_creation
from max_gifts.music import finish


def exercise(dsn):
    app = FastAPI()

    def owner(value):
        if value != "fixture":
            raise HTTPException(401)
        return 121

    register_creation(app, dsn, owner)
    client = TestClient(app, headers={"X-Max-Init-Data": "fixture"})
    prefix = "/app/api/create"
    assert TestClient(app).get(prefix).status_code == 401
    state = client.get(prefix).raise_for_status().json()
    assert state["stage"] == "home"

    def action(d, name, value=""):
        return client.post(prefix, json={"revision": d["revision"], "action": name, "value": value})

    story = action(state, "start").raise_for_status().json()
    assert story["stage"] == "story" and story["voice"]
    assert action(story, "genre", "rock").status_code == 409
    assert action(story, "story", "а").status_code == 422
    typed = action(story, "story", "Другу на день рождения, вместе встречали рассвет у маяка.").raise_for_status().json()
    assert typed["stage"] == "mood"
    assert action(story, "story", "Нельзя перезаписать черновик старой кнопкой").status_code == 409
    story = action(typed, "back").raise_for_status().json()
    assert story["stage"] == "story"

    wav = io.BytesIO()
    with wave.open(wav, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(b"\x00\x04\x00\xfc" * 8000)
    voice_url = prefix + "/voice?revision=" + str(story["revision"])
    assert client.post(voice_url, content=b"bad", headers={"Content-Type": "text/plain"}).status_code == 415
    assert client.post(voice_url, content=b"x" * 4_000_001, headers={"Content-Type": "audio/wav"}).status_code == 413
    state = client.post(voice_url, content=wav.getvalue(),
                        headers={"Content-Type": "audio/wav"}).raise_for_status().json()
    assert state["stage"] == "waiting" and state["progress"] == "voice"
    assert client.post(voice_url, content=wav.getvalue(), headers={"Content-Type": "audio/wav"}).status_code == 409

    transcript = "Для друга. Как мы летом встречали рассвет у маяка."
    words = "\n".join(("Рассвет у маяка", "С тобой смешно и весело",
                       "Друзья на все года", "Мы встретились у берега") * 3)

    def fake(req):
        if req.url.host == "stt.api.cloud.yandex.net":
            assert len(req.content) == 32000
            return httpx.Response(200, json={"result": transcript})
        assert req.url.host == "ai.api.cloud.yandex.net"
        return httpx.Response(200, json={
            "usage": {"prompt_tokens": 20, "completion_tokens": 30},
            "choices": [{"message": {"content": json.dumps({"lyrics": words, "facts": []})}}],
        })

    with httpx.Client(transport=httpx.MockTransport(fake)) as ai, psycopg.connect(dsn) as db:
        assert process(dsn, ai, "fixture", "fixture", set())
        assert not db.execute("SELECT 1 FROM ai_jobs WHERE audio_bytes IS NOT NULL").fetchone()
        state = client.get(prefix).raise_for_status().json()
        assert state["stage"] == "mood" and state["history"] == transcript
        state = action(state, "mood", "warm").raise_for_status().json()
        assert state["stage"] == "style" and "skablend" in state["moreGenres"]
        state = action(state, "genre", "skablend").raise_for_status().json()
        assert state["stage"] == "review" and state["genre"] == "skablend"
        state = action(state, "generate").raise_for_status().json()
        assert state["stage"] == "waiting" and state["progress"] == 1
        assert action(state, "generate").status_code == 409
        assert process(dsn, ai, "fixture", "fixture", set())
        state = client.get(prefix).raise_for_status().json()
        assert state["stage"] == "waiting" and state["progress"] == 2
        with psycopg.connect(dsn) as worker:
            rev = worker.execute("SELECT revision FROM music_jobs WHERE user_id=121").fetchone()[0]
            finish(worker, 121, rev, "ok", json.dumps(["first-token", "second-token"]))
        state = client.get(prefix).raise_for_status().json()
        assert state["stage"] == "checkout" and state["gift"]
        row = db.execute("SELECT assets FROM gifts WHERE id=%s", (state["gift"],)).fetchone()[0]
        assert [row["audio1"], row["audio2"]] == ["first-token", "second-token"]
        assert row["song"]["lyrics"] == words
        assert row["song"]["mood"] == "warm" and row["song"]["style"] == "skablend"

    print("PASS mini creation: auth, text, voice, no duplicate, mood, genre, both gifts")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT / ".venv") as directory, patch.dict(os.environ,
            APP_ENV="dev", FULL_SONGS="1", MUSIC_ENABLED="1", VOICE_ENABLED="1",
            AI_ENABLED="1", GENERATION_USER_ID="*"):
        with postgres(Path(directory)) as dsn, psycopg.connect(dsn, autocommit=True) as db:
            for path in sorted((ROOT / "db").glob("*.sql")):
                db.execute(path.read_text(encoding="utf-8"))
            exercise(dsn)
