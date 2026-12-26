from datetime import date
import hashlib
import secrets
from pathlib import Path

import psycopg
from fastapi import Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

ROOT = Path(__file__).with_name("webapp")
COOKIE = "__Host-spoemsya"
PRIVATE = {"Cache-Control":"private, no-store", "Referrer-Policy":"no-referrer",
           "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue(conn, uid, purpose, seconds):
    token = secrets.token_urlsafe(18 if purpose == "code" else 32)
    conn.execute("DELETE FROM admin_access WHERE expires<=now() OR (purpose='code' AND uid=%s)", (uid,))
    conn.execute("INSERT INTO admin_access VALUES(%s,%s,%s,now()+%s*interval '1 second')",
                 (hashed(token),uid,purpose,seconds))
    return token


def check(conn, request):
    token = request.cookies.get(COOKIE,"")
    if not conn.execute("""SELECT 1 FROM admin_access a JOIN mini_admin m ON m.user_id=a.uid
                            WHERE digest=%s AND purpose='session' AND expires>now()""",
                        (hashed(token),)).fetchone():
        raise HTTPException(401)


class Funding(BaseModel):
    effective: date
    rub: float = Field(gt=0, le=10000000)
    credits: float = Field(gt=0, le=1000000000)
    threshold: int = Field(ge=16, le=1000000)


class Campaign(BaseModel):
    tag: str = Field(pattern=r"^[a-z0-9_]{2,36}$")
    title: str = Field(min_length=1,max_length=70)
    spend: float = Field(ge=0, le=10000000)


def dashboard(conn):
    conn.execute("SET LOCAL TIME ZONE 'Europe/Moscow'")
    def rows(sql):
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(sql).fetchall()

    return dict(
        balance=rows("SELECT credits,checked,low_limit,alert_level FROM dashboard_epoch")[0],
        usd_rates=rows("SELECT * FROM kie_usd_rates ORDER BY effective DESC"),
        rates=rows("SELECT * FROM kie_rates ORDER BY effective DESC"),
        people=rows("""WITH identities AS (
            SELECT user_id FROM users UNION SELECT user_id FROM mini_visitors
            UNION SELECT user_id FROM mini_choices
        ) SELECT i.user_id::text AS uid, least(v.first_open,u.first_seen_at) AS first,
          v.first_open, greatest(u.last_seen_at,v.last_open) AS last_seen, v.source,
          u.welcome_reserved_at AS started,u.welcome_completed_at AS ready,
          v.returned_at, m.user_id IS NOT NULL AS owner
          FROM identities i LEFT JOIN users u USING(user_id) LEFT JOIN mini_visitors v USING(user_id)
          LEFT JOIN mini_admin m USING(user_id) ORDER BY last_seen DESC"""),
        choices=rows("SELECT user_id::text uid,kind,chosen_at at_time FROM mini_choices ORDER BY chosen_at"),
        days=rows("SELECT uid::text,day FROM app_days"),
        orders=rows("""WITH orders AS (SELECT j.user_id::text uid,j.created_at at_time,'card' kind,j.status,
          CASE WHEN j.created_at>now()-interval '30 days' THEN j.description END brief,
          j.art_style style, b.id IS NOT NULL bundled,
          coalesce(b.id=u.welcome_bundle_id,false) free, j.source_gift_id IS NOT NULL redo,
          j.pack_id IS NOT NULL AS pack, j.provider_task IS NOT NULL AS submitted,
          NULL::float seconds,j.provider_task task,coalesce(b.id,j.request_id)::text order_key
          FROM card_creation_jobs j LEFT JOIN mini_bundles b ON b.user_id=j.user_id AND b.card_request=j.request_id
          LEFT JOIN users u ON u.user_id=j.user_id
          UNION ALL
          SELECT j.user_id::text,j.created_at,'song',j.status,
            CASE WHEN j.created_at>now()-interval '30 days' THEN coalesce(r.brief,b.brief,
            CASE WHEN d.data->>'music_revision'=j.revision::text THEN d.history END) END,
            r.style, b.id IS NOT NULL, coalesce(b.id=u.welcome_bundle_id OR (d.data->>'music_revision'=j.revision::text
              AND d.data->>'mini_bundle'=u.welcome_bundle_id::text),false),
            j.redo_of IS NOT NULL,false,j.task_id IS NOT NULL AND j.status<>'cached',
            extract(epoch from j.finished_at-j.created_at)::float,j.task_id,coalesce(r.bundle::text,'song-'||j.revision)
          FROM music_jobs j LEFT JOIN users u USING(user_id) LEFT JOIN drafts d USING(user_id)
          LEFT JOIN LATERAL (SELECT * FROM song_requests WHERE uid=j.user_id AND revision<=j.revision
            AND created_at<=j.created_at AND created_at>=j.created_at-interval '2 hours' ORDER BY revision DESC LIMIT 1) r ON true
          LEFT JOIN mini_bundles b ON b.user_id=j.user_id AND b.id=r.bundle
          )
          SELECT o.uid,o.at_time,o.kind,o.status,o.brief,o.style,o.bundled,o.free,o.redo,o.pack,
                 o.submitted,o.seconds,md5(o.uid||o.order_key) order_key, CASE WHEN o.status='cached' THEN 0 ELSE k.credits END AS credits,
                 k.credits*r.rub/r.credits AS rubles
          FROM orders o LEFT JOIN kie_spend k ON k.task=o.task AND o.status<>'cached'
          LEFT JOIN LATERAL (SELECT * FROM kie_rates WHERE effective<=(o.at_time AT TIME ZONE 'Europe/Moscow')::date
                             ORDER BY effective DESC LIMIT 1) r ON true
          UNION ALL
          SELECT k.uid::text,k.created_at,k.kind,k.status,NULL,NULL,false,k.free,k.redo,false,true,
                 NULL,md5(k.task),k.credits,k.credits*r.rub/r.credits
          FROM kie_spend k LEFT JOIN LATERAL (SELECT * FROM kie_rates WHERE effective<=k.created_at::date
            ORDER BY effective DESC LIMIT 1) r ON true
          WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.task=k.task)
          ORDER BY at_time DESC"""),
        campaigns=rows("SELECT * FROM ad_sources ORDER BY tag"),
        jobs=rows("""SELECT kind,status,count(*) total FROM ai_jobs GROUP BY kind,status"""),
        tracking=rows("SELECT since FROM dashboard_epoch")[0]["since"],
        today=rows("SELECT current_date AS day")[0]["day"],
    )


def register_dashboard(app, dsn, owner):
    @app.get("/app/admin/view")
    def page():
        return FileResponse(ROOT/"admin.html",headers=PRIVATE)

    @app.post("/app/admin/code")
    def code(response: Response, x_max_init_data: str = Header(default="")):
        uid = owner(x_max_init_data)
        response.headers.update(PRIVATE)
        with psycopg.connect(dsn) as conn:
            if not conn.execute("SELECT 1 FROM mini_admin WHERE user_id=%s",(uid,)).fetchone():
                raise HTTPException(403)
            return {"code":issue(conn,uid,"code",300)}

    @app.post("/app/admin/login")
    def login(response: Response, x_access: str = Header(default="",max_length=64)):
        response.headers.update(PRIVATE)
        with psycopg.connect(dsn) as conn:
            row = conn.execute("""DELETE FROM admin_access WHERE digest=%s AND purpose='code'
                AND expires>now() AND uid IN (SELECT user_id FROM mini_admin) RETURNING uid""",
                (hashed(x_access),)).fetchone()
            if not row:
                raise HTTPException(401)
            response.set_cookie(COOKIE,issue(conn,row[0],"session",43200),secure=True,
                                httponly=True,samesite="strict",max_age=43200)
        return {"ok":True}

    @app.get("/app/admin/data")
    def data(request: Request, response: Response):
        response.headers.update(PRIVATE)
        with psycopg.connect(dsn) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            check(conn,request)
            return dashboard(conn)

    @app.post("/app/admin/campaign")
    def campaign(body: Campaign, request: Request, x_admin: str = Header(default="")):
        if x_admin!="1" or not body.title.strip():
            raise HTTPException(403)
        with psycopg.connect(dsn) as conn:
            check(conn,request)
            conn.execute("""INSERT INTO ad_sources VALUES(%s,%s,%s)
                ON CONFLICT(tag) DO UPDATE SET title=excluded.title,spend=excluded.spend""",
                (body.tag,body.title.strip(),body.spend))
        return {"ok":True}

    @app.post("/app/admin/logout")
    def logout(request: Request,response: Response):
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM admin_access WHERE purpose='session' AND digest=%s",
                         (hashed(request.cookies.get(COOKIE,"")),))
        response.delete_cookie(COOKIE,secure=True,httponly=True,samesite="strict")
        return {"ok":True}

    @app.post("/app/admin/funding")
    def funding(body: Funding, request: Request, x_admin: str = Header(default="")):
        if x_admin!="1":
            raise HTTPException(403)
        with psycopg.connect(dsn) as conn:
            check(conn,request)
            conn.execute("""INSERT INTO kie_rates VALUES(%s,%s,%s) ON CONFLICT(effective)
                DO UPDATE SET rub=excluded.rub,credits=excluded.credits""",
                (body.effective,body.rub,body.credits))
            conn.execute("UPDATE dashboard_epoch SET low_limit=%s,requested=now()", (body.threshold,))
        return {"ok":True}

    @app.get("/app/admin/balance")
    def balance(request: Request, response: Response):
        response.headers.update(PRIVATE)
        with psycopg.connect(dsn) as conn:
            check(conn,request)
            row = conn.execute("SELECT credits,checked FROM dashboard_epoch").fetchone()
            conn.execute("UPDATE dashboard_epoch SET requested=now() WHERE checked IS NULL OR checked<now()-interval '1 minute'")
        return {"credits":row[0],"checked":row[1]}
