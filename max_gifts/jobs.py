"""Durable AI work. External requests run outside the webhook transaction."""

import logging
import os
import subprocess
import time
from dataclasses import replace

import httpx
import psycopg
from psycopg.types.json import Jsonb

from .ai import DEFAULT, RATES, generate, recognize, speech
from .chat_navigation import navigation_only
from .dialog import Draft, LimitReached, begin_task, finish_song_task, restore_feedback, screen, transition

logger = logging.getLogger(__name__)


def services(conn, uid):
    allowed_user = os.getenv("GENERATION_USER_ID")
    if allowed_user not in (None, "*", str(uid)):
        return {}
    music = {}
    if os.getenv("MUSIC_ENABLED") == "1":
        from .music import enqueue as queue_music
        music["preview"] = lambda d: queue_music(conn, uid, d)
    if os.getenv("AI_ENABLED") != "1":
        return music

    def enqueue(d, url=None):
        model = "speechkit" if url else os.getenv("AI_MODEL", DEFAULT)
        if not url and model not in RATES:
            raise ValueError("Unsupported AI_MODEL")
        conn.execute("SELECT pg_advisory_xact_lock(862170)")
        total, mine = conn.execute(
            "SELECT count(*),count(*) FILTER(WHERE user_id=%s) FROM ai_jobs WHERE created_at>now()-interval '24 hours'",
            (uid,),
        ).fetchone()
        daily_limit = int(os.getenv("AI_DAILY_LIMIT", "100"))
        user_limit = int(os.getenv("AI_USER_LIMIT", "8"))
        if (daily_limit and total >= daily_limit) or (user_limit and mine >= user_limit):
            raise LimitReached
        conn.execute(
            """INSERT INTO ai_jobs(user_id,revision,kind,model,audio_url,audio_bytes)
               VALUES(%s,%s,%s,%s,%s,%s)""",
            (uid, d.revision, d.data["task"], model, url if isinstance(url, str) else None,
             url if isinstance(url, bytes) else None),
        )

    result = dict.fromkeys(("lyrics", "adapt", "suggest"), enqueue)
    if os.getenv("VOICE_ENABLED") == "1":
        result["speech"] = enqueue
    if music:
        def song(d):
            if not d.data.get("redo_source") and int(os.getenv("MUSIC_USER_LIMIT", "2")) and conn.execute(
                """SELECT 1 FROM music_jobs WHERE user_id=%s AND redo_of IS NULL
                    AND status IN ('ok','queued','sending','polling','unknown')""", (uid,)).fetchone():
                raise LimitReached("Вы уже создали бесплатную песню. Фрагменты останутся в чате.")
            daily_limit = int(os.getenv("MUSIC_DAILY_LIMIT", "10"))
            if daily_limit and conn.execute(
                """SELECT count(*) FROM music_jobs WHERE status <> 'cached'
                    AND created_at>now()-interval '24 hours'"""
            ).fetchone()[0] >= daily_limit:
                raise LimitReached("Сегодня все места заняты. История сохранена, попробуйте завтра.")
            enqueue(d)
        result["song"] = song
    return result | music


def current(conn, uid):
    return Draft(
        *conn.execute(
            "SELECT stage,revision,history,style,data FROM drafts WHERE user_id=%s FOR UPDATE",
            (uid,),
        ).fetchone()
    )


def process(dsn, client, key, folder, hosts):
    with psycopg.connect(dsn) as conn:
        job = conn.execute("""SELECT user_id,revision,kind,model,audio_url,audio_bytes,started_at IS NOT NULL
          FROM ai_jobs WHERE finished_at IS NULL AND (started_at IS NULL OR started_at<now()-interval '5 minutes')
          ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
        if not job:
            return False
        uid, rev, kind, model, url, audio, expired = job
        d = current(conn, uid)
        # A crashed request can already be billable. Do not replay it.
        conn.execute(
            "UPDATE ai_jobs SET started_at=now(),audio_url=NULL,audio_bytes=NULL WHERE user_id=%s AND revision=%s",
            (uid, rev),
        )
    result = None
    facts = []
    usage = {}
    status = "expired" if expired else "superseded"
    if not expired and d.data.get("task_id") == rev:
        try:
            if kind == "speech":
                if audio is not None:
                    result, facts = recognize(client, audio, key, usage)
                else:
                    result, facts = speech(client, url, hosts, key, usage)
            else:
                result, facts = generate(client, d, model, key, folder, usage)
            status = "ok"
        except (
            httpx.HTTPError,
            subprocess.SubprocessError,
            OSError,
            ValueError,
            TypeError,
            LookupError,
            AttributeError,
            RuntimeError,
        ) as exc:
            status = type(exc).__name__
            if isinstance(exc, httpx.HTTPStatusError):
                status += str(exc.response.status_code)
            logger.warning("AI job failed: %s", status)
    arrangement = usage.pop("revision_arrangement", None)
    story_arrangement = usage.pop("story_arrangement", None)
    with psycopg.connect(dsn) as conn:
        if not conn.execute(
            """UPDATE ai_jobs SET finished_at=now(),status=%s,usage_data=%s
            WHERE user_id=%s AND revision=%s AND finished_at IS NULL RETURNING revision""",
            (status, Jsonb(usage), uid, rev),
        ).fetchone():
            return True
        d = current(conn, uid)
        new = finish_song_task(d, rev, result)
        if new == d:
            return True
        if kind == "speech" and result:
            if new.stage == "transcript":
                data = new.data.copy()
                target = data.pop("speech_target")
                data.pop("transcript")
                target_draft = replace(new, stage=target, data=data)
                try:
                    new, bodies = transition(target_draft, text=result, services=services(conn, uid))
                except LimitReached as exc:
                    new = target_draft
                    bodies = [screen(new, notice=str(exc) or "Лимит за сутки исчерпан. Попробуйте позже.")]
            else:
                new.data["auto_voice"] = True
                bodies = []
            conn.execute(
                "UPDATE drafts SET stage=%s, revision=%s, history=%s, style=%s, data=%s,"
                " updated_at=now() WHERE user_id=%s",
                (new.stage, new.revision, new.history, new.style, Jsonb(new.data), uid),
            )
            if not navigation_only():
                for body in bodies:
                    body["_move_screen"] = True
                    conn.execute("INSERT INTO outbox(user_id,body) VALUES(%s,%s)", (uid, Jsonb(body)))
            return True
        if result and kind == "lyrics" and story_arrangement:
            new.data["arrangement"] = story_arrangement
        if result and new.data.get("song_feedback") and arrangement:
            new.data["revision_arrangement"] = arrangement
        warning = ""
        if kind == "lyrics" and new.data.pop("auto_song", False) and result:
            queue = services(conn, uid).get("preview")
            try:
                if not queue:
                    raise LimitReached("Музыка временно недоступна. Слова сохранены.")
                pending = begin_task(new, "preview")
                queue(pending)
                if new.stage != "waiting" and new.data.get("resume") == "review":
                    pending = replace(pending, stage=new.stage, data={**pending.data, "resume": "waiting"})
                new = pending
            except LimitReached as exc:
                if new.data.get("song_feedback"):
                    new = restore_feedback(new)
                warning = str(exc) or "Лимит за сутки исчерпан. Слова сохранены."
        if facts and kind == "lyrics":
            new = replace(new, data={**new.data, "facts": facts})
        conn.execute(
            "UPDATE drafts SET stage=%s, revision=%s, style=%s, data=%s, updated_at=now() WHERE user_id=%s",
            (new.stage, new.revision, new.style, Jsonb(new.data), uid),
        )
        if navigation_only():
            return True
        note = (
            ""
            if result
            else (
                "Не удалось распознать голос. Запишите до 30 секунд или напишите текст."
                if kind == "speech"
                else "Не удалось подготовить текст. Черновик сохранён, попробуйте ещё раз."
            )
        )
        if new.data.get("task") == "preview" and new.stage != "waiting":
            return True
        note = warning or note
        if d.stage == "waiting":
            body = screen(new, notice=note)
        else:
            body = {"text": (note or "Готово!") + " Откройте /menu → Продолжить песню."}
        conn.execute(
            "INSERT INTO outbox(user_id,body) VALUES(%s,%s)", (uid, Jsonb(body))
        )
    return True


def run():
    if os.getenv("AI_ENABLED") != "1":
        return
    key, folder = os.environ["YC_API_KEY"], os.environ["YC_FOLDER_ID"]
    hosts = {
        h.strip().lower()
        for h in os.getenv("MAX_AUDIO_HOSTS", "").split(",")
        if h.strip()
    }
    if not key or not folder or (os.getenv("VOICE_ENABLED") == "1" and not hosts):
        raise SystemExit("Missing AI settings")
    with httpx.Client(timeout=65, trust_env=False) as client:
        while True:
            try:
                if not process(os.environ["DATABASE_URL"], client, key, folder, hosts):
                    time.sleep(1)
            except psycopg.OperationalError:
                logger.warning("AI database unavailable")
                time.sleep(5)


if __name__ == "__main__":
    run()
