"""Credit reconciliation for DEV generation tasks."""
import logging
from decimal import Decimal
import httpx
import psycopg
from psycopg.types.json import Jsonb
from music_core.provider import API

LOG = logging.getLogger(__name__)


def collect(conn):
    conn.execute("""
        INSERT INTO kie_spend(task,uid,kind,created_at,free,redo,status)
        SELECT j.provider_task,j.user_id,'card',j.created_at,coalesce(u.welcome_bundle_id=b.id,false),
               j.source_gift_id IS NOT NULL,j.status
        FROM card_creation_jobs j LEFT JOIN users u USING(user_id)
        LEFT JOIN mini_bundles b ON b.user_id=j.user_id AND b.card_request=j.request_id
        WHERE j.provider_task IS NOT NULL
        UNION ALL
        SELECT j.task_id,j.user_id,'song',j.created_at,
               coalesce(u.welcome_bundle_id=r.bundle OR
                        (d.data->>'music_revision'=j.revision::text AND d.data->>'mini_bundle'=u.welcome_bundle_id::text),false),
               j.redo_of IS NOT NULL,j.status
        FROM music_jobs j LEFT JOIN users u USING(user_id) LEFT JOIN drafts d USING(user_id)
        LEFT JOIN LATERAL (SELECT bundle FROM song_requests WHERE uid=j.user_id AND revision<=j.revision
            AND created_at BETWEEN j.created_at-interval '2 hours' AND j.created_at
            ORDER BY revision DESC LIMIT 1) r ON true
        WHERE j.task_id IS NOT NULL AND j.status<>'cached'
        ON CONFLICT(task) DO NOTHING""")
    conn.execute("""UPDATE kie_spend k SET status=j.status FROM music_jobs j
                    WHERE j.task_id=k.task AND k.status IS DISTINCT FROM j.status""")
    conn.execute("""UPDATE kie_spend k SET status=j.status FROM card_creation_jobs j
                    WHERE j.provider_task=k.task AND k.status IS DISTINCT FROM j.status""")


def reconcile(dsn, client, key, limit=1):
    with psycopg.connect(dsn) as conn:
        collect(conn)
        tasks = conn.execute("""UPDATE kie_spend SET attempts=attempts+1,
            retry_at=now()+least(60,1+attempts*5)*interval '1 minute'
            WHERE task IN (SELECT task FROM kie_spend WHERE credits IS NULL AND retry_at<=now()
            AND status NOT IN ('polling','sending','queued') ORDER BY retry_at LIMIT %s
            FOR UPDATE SKIP LOCKED) RETURNING task,kind""",(limit,)).fetchall()
    for task,kind in tasks:
        base = API if kind=="song" else "https://api.kie.ai/api/v1/jobs/"
        try:
            reply = client.get(base+"recordInfo",params={"taskId":task},
                               headers={"Authorization":"Bearer "+key},timeout=6).raise_for_status().json()
            data = reply.get("data") or {}
            value = data.get("creditsConsumed")
            if reply.get("code")!=200 or data.get("taskId")!=task or type(value) not in (float,int):
                continue
            with psycopg.connect(dsn) as conn:
                conn.execute("UPDATE kie_spend SET credits=%s,checked=now() WHERE task=%s AND credits IS NULL",
                             (Decimal(str(value)),task))
        except (httpx.HTTPError,ValueError,AttributeError):
            LOG.warning("Kie task billing unavailable")


def balance_update(conn, value):
    old, threshold = conn.execute("SELECT alert_level,low_limit FROM dashboard_epoch FOR UPDATE").fetchone()
    level = 2 if value<16 else 1 if value<=threshold else 0
    conn.execute("UPDATE dashboard_epoch SET credits=%s,checked=now(),alert_level=%s",(value,level))
    if level>old:
        prefix = "⚠️ Пора пополнить Kie" if level==1 else "🔴 Кредитов Kie меньше чем на комплект"
        message = f"{prefix}. Осталось {value:g} кр. Проверьте баланс в разделе «Система»."
        conn.execute("""INSERT INTO outbox(user_id,body) SELECT user_id,%s FROM mini_admin
                        WHERE user_id IS NOT NULL""",(Jsonb({"text":message}),))
