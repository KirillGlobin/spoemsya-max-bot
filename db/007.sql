ALTER TABLE users ADD COLUMN IF NOT EXISTS screen_mid text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS screen_sent_at timestamptz;

WITH historical AS (
    SELECT user_id, clip, finished_at, CASE WHEN left(clip, 1) = '[' THEN clip::jsonb END AS tracks
    FROM music_jobs
    WHERE finished_at > now()-interval '30 days' AND status IN ('ok','cached')
)
INSERT INTO gifts(user_id,delivery_key,label,assets,expires_at)
SELECT DISTINCT ON (user_id,clip)
    user_id, 'dev-song:'||user_id::text||':'||md5(clip),
    'Песня от '||to_char(finished_at AT TIME ZONE 'Europe/Moscow','DD.MM.YYYY'),
    jsonb_build_object('audio1',tracks->>0,'audio2',tracks->>1), finished_at+interval '30 days'
FROM historical
WHERE jsonb_typeof(tracks->0) = 'string' AND jsonb_typeof(tracks->1) = 'string'
ORDER BY user_id,clip,finished_at
ON CONFLICT(delivery_key) DO NOTHING;

UPDATE music_files AS f SET expires_at = j.finished_at+interval '30 days'
FROM music_jobs AS j
WHERE f.task_id=j.task_id AND f.paid_at IS NULL AND f.expires_at>now()
  AND f.expires_at < j.finished_at+interval '30 days'
  AND j.status='ok' AND left(j.clip, 1) = '[';
