"""The creation wizard uses the same draft, limits and workers as the MAX chat."""
from dataclasses import replace
from typing import Literal

import psycopg
from .analytics import record_choice
from fastapi import Header, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .dialog import Draft, FIELDS, LimitReached, MOODS, MORE, STYLES, full_songs, transition
from .jobs import current, services

MAX_AUDIO = 4_000_000
AUDIO_TYPES = {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav", "audio/mpeg",
               "audio/x-wav", "audio/aac", "video/webm"}
WIZARD_STAGES = {"story", "mood", "style", "more", "review", "approved", "waiting", "checkout"}


class CreateAction(BaseModel):
    revision: int
    action: Literal["start", "reset", "story", "mood", "genre", "back", "generate"]
    value: str = Field(default="", max_length=1800)


def active_stage(draft):
    if draft.stage in {"menu", "reset", "gifts", "gift", "card", "card_review"}:
        return draft.data.get("resume") or "home"
    return draft.stage


def snapshot(conn, uid, d):
    stage = active_stage(d)
    if stage not in WIZARD_STAGES | {"home"}:
        stage = "other"
    if stage == "checkout" and not d.data.get("mini_create"):
        stage = "home"
    response = {
        "stage": "style" if stage == "more" else stage,
        "revision": d.revision,
        "history": d.history,
        "mood": d.data.get("mood", ""),
        "genre": d.style,
        "moodLabel": MOODS.get(d.data.get("mood"), ""),
        "genreLabel": (STYLES | MORE).get(d.style, ""),
        "voice": "speech" in services(conn, uid),
        "hasLyrics": bool(d.data.get("lyrics")),
        "bundle": d.data.get("mini_bundle"),
    }
    if stage == "mood":
        response["moods"] = MOODS
    if stage in {"style", "more"}:
        response.update(genres=STYLES, moreGenres=MORE)
    if stage == "waiting":
        task = d.data.get("task")
        response["progress"] = "voice" if task == "speech" else 1 if task == "lyrics" else 3 if d.data.get("music_step") else 2
    if stage == "checkout":
        row = conn.execute(
            """SELECT id FROM gifts WHERE user_id=%s AND expires_at>now()
               AND assets->>'audio1'=%s AND assets->>'audio2'=%s ORDER BY id DESC LIMIT 1""",
            (uid, d.data.get("clip"), d.data.get("second_audio")),
        ).fetchone()
        response["gift"] = row[0] if row else None
    if stage == "story" and d.data.get("mini_create"):
        row = conn.execute(
            "SELECT status,usage_data->>'voice_issue' FROM ai_jobs WHERE user_id=%s AND kind='speech' AND revision=%s",
            (uid, d.revision - 1),
        ).fetchone()
        if row and row[0] != "ok":
            notes = {
                "silent_input": "Микрофон записал почти тишину. Проверьте выбранный микрофон и послушайте новую запись перед отправкой.",
                "invalid_audio": "Не удалось открыть запись. Попробуйте записать ещё раз, до 30 секунд.",
                "no_clear_speech": "Речь не удалось распознать. Послушайте запись и попробуйте ещё раз, ближе к микрофону.",
            }
            response["note"] = notes.get(row[1], "Не удалось разобрать голосовое. Попробуйте ещё раз или напишите историю.")
    if stage == "approved" and d.data.get("mini_create"):
        response["note"] = "Запись не получилась. Слова сохранены, можно попробовать ещё раз."
    return response


def click(d, action, actions):
    return transition(d, action=f"{d.revision}:{action}", services=actions)[0]


def save(conn, uid, d):
    conn.execute(
        """UPDATE drafts SET stage=%s,revision=%s,history=%s,style=%s,data=%s,updated_at=now()
           WHERE user_id=%s""",
        (d.stage, d.revision, d.history, d.style, Jsonb(d.data), uid),
    )


def mutate(conn, uid, request, recording=None, *, bundle=None):
    if request.action in {"start", "reset"}:
        conn.execute(
            "INSERT INTO users(user_id,first_seen_at,last_seen_at) VALUES(%s,now(),now()) ON CONFLICT DO NOTHING",
            (uid,),
        )
        conn.execute(
            "INSERT INTO drafts(user_id,stage,revision) VALUES(%s,'menu',0) ON CONFLICT DO NOTHING",
            (uid,),
        )
    if not conn.execute("SELECT 1 FROM drafts WHERE user_id=%s", (uid,)).fetchone():
        raise HTTPException(409, "Сначала откройте создание песни.")
    d = current(conn, uid)
    if d.revision != request.revision:
        raise HTTPException(409, "Черновик изменился. Открыли текущий шаг.")
    original = d
    actions = services(conn, uid)
    stage, act = active_stage(d), request.action
    if act in {"start", "reset"}:
        if stage == "waiting":
            raise HTTPException(409, "Дождитесь текущей задачи.")
        if act == "start" and stage not in {"home", "checkout"}:
            return snapshot(conn, uid, d)
        # Reuse the chat's clean start while preserving the separately saved card text.
        clean = {"card": d.data["card"]} if d.data.get("card") else {}
        new = click(replace(d, stage="menu", data=clean), "new", actions)
    else:
        if stage != d.stage and stage in WIZARD_STAGES:
            d = click(replace(d, stage="menu"), "resume", actions)
        if act == "story" and d.stage == "story":
            if recording is not None:
                if "speech" not in actions:
                    raise HTTPException(503, "Голосовой ввод сейчас недоступен. Напишите историю.")
                new, _ = transition(d, audio=recording, services=actions)
            else:
                value = request.value.strip()
                if not FIELDS["story"][1] <= len(value) <= FIELDS["story"][2] or value.startswith("/"):
                    raise HTTPException(422, "Напишите историю длиной от 3 до 1 800 знаков.")
                new, _ = transition(d, text=value, services=actions)
        elif act == "mood" and d.stage == "mood" and request.value in MOODS:
            new = click(d, "pick." + request.value, actions)
        elif act == "genre" and d.stage in {"style", "more"} and request.value in STYLES | MORE:
            stage_for_choice = "style" if request.value in STYLES else "more"
            new = click(replace(d, stage=stage_for_choice), "pick." + request.value, actions)
        elif act == "back" and d.stage in {"mood", "style", "more", "review"} and not d.data.get("lyrics"):
            parent = {"mood": "story", "style": "mood", "more": "mood", "review": "style"}[d.stage]
            new = replace(d, stage=parent, revision=d.revision + 1, style="")
        elif act == "generate" and d.stage in {"review", "approved"}:
            if "song" not in actions or not full_songs():
                raise HTTPException(503, "Запись песни сейчас недоступна.")
            if bundle:
                d = replace(d, data={**d.data, "mini_bundle": str(bundle)})
            callback = "preview" if d.stage == "approved" else "approve" if d.data.get("lyrics") else "song"
            new = click(d, callback, actions)
        else:
            raise HTTPException(409, "Этот шаг уже изменился. Проверьте текущий черновик.")
    if new.revision <= original.revision:
        raise HTTPException(422, "Не удалось принять ответ. Проверьте данные и повторите.")
    if act == "generate":
        conn.execute("""INSERT INTO song_requests(uid,revision,brief,style,bundle)
                        VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                     (uid,new.revision,d.history,d.style,bundle))
    if act == "generate" and not bundle:
        record_choice(conn, uid, "song")
    new.data["mini_create"] = True
    save(conn, uid, new)
    return snapshot(conn, uid, new)


def register_creation(app, dsn, owner):
    @app.get("/app/api/create")
    def creation_state(x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        with psycopg.connect(dsn) as conn:
            row = conn.execute(
                "SELECT stage,revision,history,style,data FROM drafts WHERE user_id=%s", (uid,)
            ).fetchone()
            return snapshot(conn, uid, Draft(*row) if row else Draft())

    def apply(uid, cmd, recording=None):
        with psycopg.connect(dsn) as conn:
            try:
                return mutate(conn, uid, cmd, recording)
            except LimitReached as exc:
                raise HTTPException(429, str(exc) or "Лимит на сегодня исчерпан. Черновик сохранён.") from None

    @app.post("/app/api/create")
    def creation_action(cmd: CreateAction, x_max_init_data: str = Header(default="")):
        return apply(owner(x_max_init_data), cmd)

    @app.post("/app/api/create/voice")
    async def creation_voice(request: Request, revision: int, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if mime not in AUDIO_TYPES:
            raise HTTPException(415, "Этот формат голосового не поддерживается.")
        audio = bytearray()
        async for part in request.stream():
            if len(audio) + len(part) > MAX_AUDIO:
                raise HTTPException(413, "Голосовое должно быть до 4 МБ и 30 секунд.")
            audio.extend(part)
        if not audio:
            raise HTTPException(422, "Запись пустая. Попробуйте ещё раз.")
        cmd = CreateAction(revision=revision, action="story")
        return await run_in_threadpool(apply, uid, cmd, bytes(audio))
