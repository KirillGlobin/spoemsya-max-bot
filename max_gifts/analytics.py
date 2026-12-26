"""DEV only. Signed visitors, accepted actions and aggregate owner report."""
import hashlib
from urllib.parse import parse_qsl

import psycopg
from fastapi import Header, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field


def record_choice(conn, uid, kind):
    conn.execute("INSERT INTO mini_choices(user_id,kind) VALUES(%s,%s)", (uid, kind))


def visit(conn, uid, source):
    conn.execute("INSERT INTO app_days(uid) VALUES(%s) ON CONFLICT DO NOTHING",(uid,))
    if source.startswith("ad_") and not conn.execute(
        "SELECT 1 FROM ad_sources WHERE tag=%s",(source[3:],)
    ).fetchone():
        source = "other"
    conn.execute(
        """INSERT INTO mini_visitors(user_id,source) VALUES(%s,%s)
           ON CONFLICT (user_id) DO UPDATE SET last_open=now(),
           returned_at=coalesce(mini_visitors.returned_at, (
               SELECT now() FROM users WHERE user_id=excluded.user_id
               AND welcome_completed_at <= now()-interval '30 minutes'
           ))""", (uid, source),
    )


def report(conn, days, include_admin):
    # Group by first tracked visit. Follow later behaviour of the same people.
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute("""
            WITH cohort AS (
              SELECT v.user_id, v.source, v.returned_at, u.welcome_reserved_at AS started,
                     u.welcome_completed_at AS ready
              FROM mini_visitors v LEFT JOIN users u USING(user_id)
              WHERE (%(days)s::int=0 OR v.first_open >= now() - %(days)s * interval '1 day')
                AND (%(include)s OR NOT EXISTS (SELECT 1 FROM mini_admin a WHERE a.user_id=v.user_id))
            ), actions AS (
              SELECT c.user_id,
                bool_or(e.kind='share') AS shared,
                bool_or(e.kind='song') AS song, bool_or(e.kind='card') AS card,
                bool_or(e.kind='pair') AS pair, bool_or(e.kind='pack') AS pack
              FROM cohort c JOIN mini_choices e ON e.user_id=c.user_id AND e.chosen_at>c.ready
              GROUP BY c.user_id
            )
            SELECT count(*) AS visitors, count(started) AS started, count(ready) AS ready,
              count(returned_at) AS returned, count(*) FILTER (WHERE shared) AS shared,
              count(*) FILTER (WHERE song OR card OR pair OR pack) AS chosen,
              count(*) FILTER (WHERE returned_at IS NOT NULL AND (song OR card OR pair OR pack)) AS returning_choices,
              count(*) FILTER (WHERE song) AS song, count(*) FILTER (WHERE card) AS card,
              count(*) FILTER (WHERE pair) AS pair, count(*) FILTER (WHERE pack) AS pack,
              count(*) FILTER (WHERE source='create') AS create_entry,
              count(*) FILTER (WHERE source='gifts') AS gifts_entry,
              count(*) FILTER (WHERE source NOT IN ('create','gifts')) AS other_entry,
              (SELECT min(first_open) FROM mini_visitors) AS since
            FROM cohort LEFT JOIN actions USING(user_id)
        """, {"days": days, "include": include_admin}).fetchone()


class Invite(BaseModel):
    code: str = Field(min_length=24, max_length=64)


def register_analytics(app, dsn, owner):
    @app.post("/app/api/visit")
    def opened(x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        entry = dict(parse_qsl(x_max_init_data)).get("start_param")
        source = entry if entry and (entry in ("create", "gifts") or entry.startswith("ad_")) else "other"
        with psycopg.connect(dsn) as conn:
            visit(conn, uid, source)
            admin = conn.execute("SELECT user_id FROM mini_admin").fetchone()
        return {"admin": bool(admin and admin[0] == uid)}

    @app.post("/app/api/analytics/claim")
    def claim(invite: Invite, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        code = hashlib.sha256(invite.code.strip().encode()).hexdigest()
        with psycopg.connect(dsn) as conn:
            bound = conn.execute(
                """UPDATE mini_admin SET user_id=%s,invite_hash=NULL,expires_at=NULL
                   WHERE user_id IS NULL AND expires_at>now() AND invite_hash=%s RETURNING singleton""",
                (uid, code),
            ).fetchone()
            if not bound:
                raise HTTPException(403, "Код неверный, уже использован или истёк.")
        return {"admin": True}

    @app.get("/app/api/analytics")
    def stats(response: Response, days: int = 0, include_admin: bool = False,
              x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        response.headers["Cache-Control"] = "private, no-store"
        with psycopg.connect(dsn) as conn:
            if not conn.execute("SELECT 1 FROM mini_admin WHERE user_id=%s", (uid,)).fetchone():
                raise HTTPException(403, "Только для владельца.")
            if days not in (0, 1, 7, 30):
                raise HTTPException(422, "Выберите период.")
            return report(conn, days, include_admin)
