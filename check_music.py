from dataclasses import replace
"""Offline billing and preview tests. No real credentials or outbound requests."""

import json
import os
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
import psycopg
from imageio_ffmpeg import get_ffmpeg_exe
from psycopg.types.json import Jsonb

from check_dev import ROOT, postgres
from max_gifts import music, storage
from max_gifts.dialog import finish_song_task, Draft, transition
from max_gifts.jobs import LimitReached, services


def exercise(dsn, tmp):
    calls = []
    objects = {}

    class LocalS3:
        def put_object(self, Bucket, Key, Body, ContentType):
            assert Bucket == "test" and ContentType == "audio/mpeg"
            objects[Key] = Body

        def get_object(self, Bucket, Key):
            return {"Body": BytesIO(objects[Key])}

        def delete_object(self, Bucket, Key):
            objects.pop(Key, None)

    with (
        patch.dict(
            os.environ,
            S3_BUCKET="test",
            S3_ACCESS_KEY_ID="fake",
            S3_SECRET_ACCESS_KEY="fake",
        ),
        patch("boto3.client", return_value=LocalS3()),
    ):
        store = storage.Songs()

    storage.probe(store)
    assert not objects

    def respond(r):
        calls.append(r.url.path)
        if r.url.path.endswith("createTask"):
            assert r.headers["authorization"] == "Bearer fake"
            params = json.loads(r.content)["input"]
            assert params["vocal_gender"] == "f" and "piano" in params["style"]
            if calls.count(r.url.path) == 2:
                raise httpx.ReadTimeout("test")
            data = {"taskId": "abc" if calls.count(r.url.path) == 1 else "remake"}
        elif r.url.path.endswith("recordInfo"):
            data = {"state": "waiting"}
            if calls.count(r.url.path) > 1:
                tracks = [
                    {"audio_url": "https://tempfile.aiquickdraw.com/" + str(i)}
                    for i in range(2)
                ]
                data = {
                    "state": "success",
                    "resultJson": json.dumps({"code": 200, "data": tracks}),
                }
        elif r.url.host == "tempfile.aiquickdraw.com":
            assert "authorization" not in r.headers
            return httpx.Response(
                200, content=tracks_local[int(r.url.path[1:])].read_bytes()
            )
        elif r.url.path == "/uploads":
            assert r.headers["authorization"] == "max"
            return httpx.Response(
                200, json={"token": "clip", "url": "https://upload.test/file"}
            )
        else:
            assert r.url.host == "upload.test" and "authorization" not in r.headers
            assert 620000 < len(r.content) < 665000
            return httpx.Response(200)
        return httpx.Response(200, json={"code": 200, "data": data})

    tracks_local = []
    for i in range(2):
        path = ROOT / f"storage/kie-01/01-{i + 1}.mp3"
        if not path.exists():
            path = tmp / f"{i}.mp3"
            subprocess.run(
                [
                    get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency={330 + i * 110}:duration=30",
                    str(path),
                ],
                check=True,
            )
        tracks_local.append(path)
    with (
        psycopg.connect(dsn, autocommit=True) as db,
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
    ):
        for path in sorted((ROOT / "db").glob("*.sql")):
            db.execute(path.read_text(encoding="utf-8"))

        def start(uid, rev, style="pop", source=None):
            d = Draft(
                "approved",
                rev,
                "",
                style,
                {"lyrics": "Свет в окне", "voice": "female", "music": "piano"},
            )
            if source:
                d.data["redo_source"] = source
            with db.transaction():
                db.execute(
                    "INSERT INTO drafts(user_id,stage,revision,style) VALUES(%s,'approved',%s,'pop') ON CONFLICT DO NOTHING",
                    (uid, rev),
                )
                waiting, _ = transition(
                    d, action=f"{rev}:preview", services=services(db, uid)
                )
                assert waiting.stage == "waiting"
                db.execute(
                    "UPDATE drafts SET stage='waiting',style=%s,revision=%s,data=%s WHERE user_id=%s",
                    (style,waiting.revision, Jsonb(waiting.data), uid),
                )

        def step():
            db.execute("UPDATE music_jobs SET next_at=now()")
            assert music.process(dsn, client, "fake", "max", store)

        start(1, 1)
        step()
        step()
        step()
        assert db.execute("SELECT stage,data->>'clip' FROM drafts").fetchone() == (
            "checkout",
            "clip",
        )
        prefix, empty, ttl = db.execute(
            "SELECT object_prefix,track1 IS NULL AND track2 IS NULL,expires_at-now() FROM music_files"
        ).fetchone()
        assert empty and 47.9 < ttl.total_seconds() / 3600 <= 48
        assert store.get(prefix) == tuple(p.read_bytes() for p in tracks_local)
        assert (
            db.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]["attachments"][0][
                "payload"
            ]["token"]
            == "clip"
        )
        start(1, 4)
        step()
        assert calls.count("/api/v1/jobs/createTask") == 1
        db.execute("UPDATE music_jobs SET created_at=now()-interval '3 days'")
        try:
            start(1, 7, "jazz")
        except LimitReached:
            pass
        else:
            raise AssertionError("Quota bypass")
        start(2, 1)
        step()
        assert not music.process(dsn, client, "fake", "max", store)
        assert db.execute(
            "SELECT status FROM music_jobs WHERE user_id=2"
        ).fetchone() == ("unknown",)
        start(3, 1)
        db.execute("UPDATE music_jobs SET started_at=now() WHERE user_id=3")
        step()
        assert calls.count("/api/v1/jobs/createTask") == 2
        for uid in (1, 2):
            try:
                storage.paid_tracks(db, store, uid, "abc")
            except PermissionError:
                pass
            else:
                raise AssertionError("unpaid")
        assert not storage.confirm_payment(db, 2, "abc", "p")
        assert storage.confirm_payment(db, 1, "abc", "p")
        assert not storage.confirm_payment(db, 1, "abc", "p")
        assert storage.paid_tracks(db, store, 1, "abc") == store.get(prefix)
        assert db.execute(
            "SELECT data->>'redo_source' FROM drafts WHERE user_id=1"
        ).fetchone() == ("abc",)
        start(1, 9, "jazz", "abc")
        step()
        step()
        assert storage.paid_tracks(db, store, 1, "remake") == store.get(prefix)
        assert db.execute(
            "SELECT count(distinct expires_at),min(expires_at)>now()+interval '29 days' FROM music_files"
        ).fetchone() == (1, True)
        for uid in (1, 2):
            try:
                start(uid, 12, "folk", "abc")
            except LimitReached:
                pass
            else:
                raise AssertionError("redo bypass")
        db.execute("UPDATE music_files SET expires_at=now()")
        storage.maintain(db, store)
        assert not objects
        db.execute(
            "INSERT INTO music_files(task_id,track1,track2) VALUES('abc',%s,%s)",
            (b"a", b"b"),
        )
        storage.maintain(db, store)
        assert list(objects.values()) == [b"a", b"b"]
        with patch.dict(os.environ, APP_ENV="dev", FULL_SONGS="1", YC_API_KEY="test", YC_FOLDER_ID="test"):
            for answer, expected in [("Река́", "Река́"), ("Речки", "Река"), ("Р́ека", "Река")]:
                with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(
                    200, json={"choices":[{"message":{"content":answer}}]}))) as mock:
                    assert music.accent_lyrics(mock, "Река") == expected
            start(9876, 1)
            with psycopg.connect(dsn) as conn:
                music.finish(conn,9876,2,"ok",json.dumps(["one","two"]))
            messages = [row[0] for row in db.execute("SELECT body FROM outbox WHERE user_id=9876 ORDER BY id")]
            d = music.current(db,9876)
            menu,_ = transition(d,action=f"{d.revision}:menu")
            _,again = transition(menu,action=f"{menu.revision}:resume")
            assert [a["payload"]["token"] for m in messages for a in m["attachments"]
                    if a["type"] == "audio"] == ["one", "two"]
            assert all(a["type"] != "audio" for m in again for a in m["attachments"])
            gift_id, assets = db.execute("SELECT id,assets FROM gifts WHERE user_id=9876").fetchone()
            assert [assets["audio1"], assets["audio2"]] == ["one", "two"]
            gift = dict(assets, id=gift_id, label="Song", expires="later")
            library, _ = transition(menu, action=f"{menu.revision}:gifts", gifts=[gift])
            card, _ = transition(library, action=f"{library.revision}:gift.{gift_id}", gifts=[gift])
            feedback, _ = transition(card, action=f"{card.revision}:revise_gift", gifts=[gift])
            assert feedback.stage == "song_feedback" and feedback.data["lyrics"] == assets["song"]["lyrics"]
            assert feedback.data["second_audio"] == "two"
            queued = []
            waiting, _ = transition(feedback, text="Ska punk, 160 BPM", services={"song": queued.append})
            assert queued == [waiting]
            blocked = replace(card, data={**card.data, "resume": "story"})
            assert transition(blocked, action=f"{blocked.revision}:revise_gift", gifts=[gift])[0] == blocked
            voice_tasks = []
            voice_services = {"speech": lambda task, url: voice_tasks.append((task, url))}
            speech_pending, _ = transition(feedback, audio="https://media.example/sample", services=voice_services)
            assert voice_tasks[0][0] == speech_pending
            assert speech_pending.data["speech_target"] == "song_feedback"
            heard = finish_song_task(speech_pending, speech_pending.revision, "Ska punk, 160 BPM")
            assert heard.stage == "transcript"
            failed = finish_song_task(speech_pending, speech_pending.revision, None)
            assert failed.stage == "song_feedback"
            assert failed.data["lyrics"] == feedback.data["lyrics"]
            waiting.data.update(revision_arrangement="ska punk, male vocal",
                                sound_brief="quiet ballad, female vocal", voice="female")
            body = music.payload(waiting, "V6_1")["input"]
            assert "ska punk" in body["style"] and "ballad" not in body["style"]
            assert "female" not in body["style"] and "vocal_gender" not in body
            assert transition(card, action=f"{card.revision}:revise_gift", gifts=[])[0] == card
            assert transition(card, action=f"{card.revision - 1}:revise_gift", gifts=[gift])[0] == card
        print("PASS full songs, resume and automatic stress")
        print(
            "PASS music: PostgreSQL, polling, two MP3s, FFmpeg, MAX mock, cache, lifetime limit, paid redo, S3 mock, migration, expiry, timeout and restart"
        )


if __name__ == "__main__":
    with (
        patch.dict(os.environ, MUSIC_ENABLED="1", AI_ENABLED="0", MUSIC_USER_LIMIT="1"),
        tempfile.TemporaryDirectory(dir=ROOT / ".venv") as directory,
    ):
        tmp = Path(directory)
        with postgres(tmp) as dsn:
            exercise(dsn, tmp)
