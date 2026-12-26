"""Integration checks with genuine ffmpeg/DB/webhook and isolated model HTTP transport."""

import json
import os
import secrets
import subprocess

import httpx
from imageio_ffmpeg import get_ffmpeg_exe

from max_gifts.ai import pcm, speech
from max_gifts.jobs import process


def check_ai(db, dsn, post, click, user, message):
    os.environ.update(
        AI_ENABLED="1",
        VOICE_ENABLED="1",
        AI_USER_LIMIT="5",
        AI_DAILY_LIMIT="10",
        AI_MODEL="aliceai-llm",
    )

    def send(**fields):
        post(
            {
                "update_type": "message_created",
                "message": {
                    **message,
                    "sender": user,
                    "body": {"mid": secrets.token_hex(8), **fields},
                },
            }
        )

    def state():
        return db.execute("SELECT stage,data FROM drafts WHERE user_id=11").fetchone()

    def tone(seconds):
        return subprocess.check_output(
            [
                get_ffmpeg_exe(),
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={seconds}",
                "-c:a",
                "libopus",
                "-f",
                "ogg",
                "pipe:1",
            ]
        )

    recording = tone(1)
    assert 31000 < len(pcm(recording)) < 33000
    try:
        pcm(tone(31))
        raise AssertionError("Long audio accepted")
    except ValueError:
        pass
    words = "Мама Света, помнишь лето\n" + "\n".join(["Пироги по воскресеньям"] * 11)
    calls = []

    def fake(req):
        calls.append(req.url.host)
        if req.url.host == "media.example":
            assert "Authorization" not in req.headers
            return httpx.Response(200, content=recording)
        assert req.headers["Authorization"] == "Api-Key fake"
        if req.url.host == "stt.api.cloud.yandex.net":
            assert len(req.content) > 31000
            return httpx.Response(200, json={"result": "Мама Света, пироги"})
        assert req.url.host == "ai.api.cloud.yandex.net"
        body = json.loads(req.content)
        assert body["model"] == "gpt://demo/aliceai-llm"
        data = json.loads(body["messages"][1]["content"])
        if data["задание"] == "lyrics":
            assert "Света" in data["история"]
            output = words
        elif data["задание"] == "suggest":
            assert data["строка"] == 2
            output = "На столе дымится чай"
        else:
            return httpx.Response(503)
        result = {"lyrics": output, "facts": ["Света", "выдумка"]}
        return httpx.Response(
            200,
            json={
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(result)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(fake)) as client:

        def work():
            assert process(dsn, client, "fake", "demo", {"media.example"})
            assert not process(dsn, client, "fake", "demo", {"media.example"})

        try:
            speech(
                client, "https://outside.example/audio", {"media.example"}, "fake", {}
            )
            raise AssertionError("Untrusted host")
        except ValueError:
            assert not calls
        click("menu")
        click("new")
        click("reset")
        send(
            attachments=[
                {"type": "audio", "payload": {"url": "https://media.example/clip"}}
            ]
        )
        assert state()[0] == "waiting"
        work()
        assert state()[0] == "mood" and "transcript" not in state()[1]
        click("pick.warm")
        click("pick.ballad")
        click("lyrics")
        click("menu")
        work()
        assert state()[0] == "menu"
        click("resume")
        assert state()[1]["lyrics"] == words and state()[1]["facts"] == ["Света"]
        assert (
            db.execute("SELECT usage_data FROM ai_jobs WHERE kind='lyrics'").fetchone()[
                0
            ]["rubles"]
            == 1.1
        )
        click("suggest")
        send(text="2 Добавь чай")
        work()
        assert state()[1]["lyrics"] == words
        assert state()[1]["proposal"] == words.replace(
            "Пироги по воскресеньям", "На столе дымится чай", 1
        )
        click("save")
        click("style")
        click("pick.pop")
        click("adapt")
        work()
        assert state()[0] == "review" and "чай" in state()[1]["lyrics"]
        click("suggest")
        send(text="1 Сделай мягче")
        db.execute(
            "UPDATE ai_jobs SET started_at=now()-interval '6 minutes' WHERE finished_at IS NULL"
        )
        work()
        assert len(calls) == 5 and state()[0] == "review"
        click("suggest")
        send(text="1 Новая строка")
        assert state()[0] == "suggest" and db.execute(
            "SELECT count(*) FROM ai_jobs"
        ).fetchone() == (5,)
        assert not db.execute(
            "SELECT 1 FROM ai_jobs WHERE audio_url IS NOT NULL"
        ).fetchone()
        os.environ.update(MUSIC_ENABLED="1", GENERATION_USER_ID="*", AI_USER_LIMIT="8")
        click("menu")
        click("new")
        click("reset")
        send(text="Мама Света, пироги")
        click("pick.warm")
        click("pick.ballad")
        click("song")
        assert state()[1]["task"] == "lyrics"
        work()
        assert state()[0] == "waiting" and state()[1]["task"] == "preview"
        assert db.execute("SELECT count(*) FROM music_jobs WHERE status='queued'").fetchone() == (1,)
        print("PASS: one tap to music queue")
    print(
        "PASS: FFmpeg, voice confirmation, AI queue, facts, edit, costs, HTTP failure, crash and daily quota"
    )
