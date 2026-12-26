"""Private Yandex Object Storage. Only the music worker has S3 credentials."""

import hashlib
import os
from uuid import uuid4

import boto3
from botocore.config import Config


class Songs:
    def __init__(self):
        self.bucket = os.environ["S3_BUCKET"]
        key, secret = os.environ["S3_ACCESS_KEY_ID"], os.environ["S3_SECRET_ACCESS_KEY"]
        if not (self.bucket.strip() and key.strip() and secret.strip()):
            raise ValueError("Missing Object Storage configuration")
        self.s3 = boto3.client(
            "s3",
            endpoint_url="https://storage.yandexcloud.net",
            region_name="ru-central1",
            aws_access_key_id=key,
            aws_secret_access_key=secret,
            config=Config(
                signature_version="s3v4",
                request_checksum_calculation="when_required",
                connect_timeout=5,
                read_timeout=30,
                retries={"total_max_attempts": 3},
            ),
        )

    def put(self, prefix, tracks):
        for i, data in enumerate(tracks):
            self.s3.put_object(
                Bucket=self.bucket,
                Key=f"{prefix}/{i}.mp3",
                Body=data,
                ContentType="audio/mpeg",
            )

    def get(self, prefix):
        return tuple(
            self.s3.get_object(Bucket=self.bucket, Key=f"{prefix}/{i}.mp3")[
                "Body"
            ].read()
            for i in range(2)
        )

    def delete(self, prefix):
        for i in range(2):
            self.s3.delete_object(Bucket=self.bucket, Key=f"{prefix}/{i}.mp3")


def reserve(conn, task):
    # Commit BEFORE upload so even a partial write can be collected later.
    return conn.execute(
        """INSERT INTO music_files(task_id,object_prefix)
        VALUES(%s,%s) ON CONFLICT(task_id) DO UPDATE SET task_id=excluded.task_id
        RETURNING object_prefix""",
        (task, "songs/" + uuid4().hex),
    ).fetchone()[0]


def maintain(conn, store):
    with conn.transaction():
        if conn.execute("SELECT to_regclass('card_files')").fetchone()[0]:
            cards = conn.execute("""SELECT user_id,request_id,object_key FROM card_files
                 WHERE expires_at<=now() FOR UPDATE SKIP LOCKED""").fetchall()
            for user_id, request_id, key in cards:
                store.s3.delete_object(Bucket=store.bucket, Key=key)
                if conn.execute("SELECT to_regclass('mini_bundles')").fetchone()[0]:
                    archived = conn.execute(
                        "SELECT song_gift_id FROM mini_bundles WHERE user_id=%s AND card_request=%s",
                        (user_id, request_id),
                    ).fetchone()
                    if archived:
                        if archived[0]:
                            store.s3.delete_object(Bucket=store.bucket, Key=f"{key}.bundle-{archived[0]}.zip")
                        conn.execute("DELETE FROM mini_bundles WHERE user_id=%s AND card_request=%s",
                                     (user_id, request_id))
                conn.execute("DELETE FROM card_files WHERE user_id=%s AND request_id=%s", (user_id, request_id))
        if conn.execute("SELECT to_regclass('mini_bundles')").fetchone()[0]:
            conn.execute("""DELETE FROM mini_bundles b WHERE b.created_at<now()-interval '31 days'
                         AND NOT EXISTS (SELECT 1 FROM card_files f
                                         WHERE f.user_id=b.user_id AND f.request_id=b.card_request)""")
        rows = conn.execute("""SELECT task_id,object_prefix FROM music_files
            WHERE expires_at<=now() FOR UPDATE SKIP LOCKED""").fetchall()
        for task, prefix in rows:
            if prefix:
                store.delete(prefix)
            conn.execute("DELETE FROM music_files WHERE task_id=%s", (task,))
    while True:
        with conn.transaction():
            row = conn.execute("""SELECT task_id,track1,track2 FROM music_files
                WHERE track1 IS NOT NULL AND object_prefix IS NULL LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:
                return
            task, *tracks = row
            prefix = "legacy/" + hashlib.sha256(task.encode()).hexdigest()
            store.put(prefix, tracks)
            if store.get(prefix) != tuple(tracks):
                raise ValueError("MP3 migration verification failed")
            conn.execute(
                """UPDATE music_files SET object_prefix=%s,track1=NULL,track2=NULL
                WHERE task_id=%s""",
                (prefix, task),
            )


def confirm_payment(conn, uid, task, payment_id):
    """Trusted payment handler only. Verify provider, amount and order binding upstream."""
    if not payment_id or not payment_id.strip():
        raise ValueError("Missing payment ID")
    with conn.transaction():
        conn.execute("SELECT user_id FROM drafts WHERE user_id=%s FOR UPDATE", (uid,))
        row = conn.execute(
            """UPDATE music_files f SET payment_id=%s,paid_at=now(),
            expires_at=now()+interval '30 days' FROM music_jobs j
            WHERE f.task_id=j.task_id AND j.task_id=%s AND j.user_id=%s
            AND j.status='ok' AND j.redo_of IS NULL AND f.expires_at>now()
            AND f.payment_id IS NULL RETURNING j.revision""",
            (payment_id, task, uid),
        ).fetchone()
        if not row:
            return False
        conn.execute(
            """UPDATE drafts SET data=(data-'payment_url') || jsonb_build_object('redo_source',%s::text)
            WHERE user_id=%s AND data->>'music_revision'=%s""",
            (task, uid, str(row[0])),
        )
        return True


def paid_tracks(conn, store, uid, task):
    with conn.transaction():
        row = conn.execute(
            """SELECT object_prefix FROM music_files JOIN music_jobs USING(task_id)
            WHERE task_id=%s AND user_id=%s AND status='ok' AND paid_at IS NOT NULL
            AND expires_at>now() FOR SHARE OF music_files""",
            (task, uid),
        ).fetchone()
        if not row:
            raise PermissionError("No current purchase")
        return store.get(row[0])


def probe(store):
    prefix = "probe/" + uuid4().hex
    tracks = (b"test-a", b"test-b")
    try:
        store.put(prefix, tracks)
        if store.get(prefix) != tracks:
            raise RuntimeError("Storage round trip failed")
    finally:
        store.delete(prefix)


if __name__ == "__main__":
    probe(Songs())
    print("Object Storage OK")
