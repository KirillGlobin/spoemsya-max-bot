CREATE TABLE IF NOT EXISTS music_jobs (
    user_id bigint NOT NULL REFERENCES drafts(user_id),
    revision integer NOT NULL,
    fingerprint text NOT NULL,
    model text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    next_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    task_id text UNIQUE,
    finished_at timestamptz,
    status text NOT NULL DEFAULT 'queued',
    clip text,
    PRIMARY KEY (user_id,revision)
);
CREATE INDEX IF NOT EXISTS music_pending ON music_jobs(next_at) WHERE finished_at IS NULL;
CREATE INDEX IF NOT EXISTS music_daily ON music_jobs(created_at);
CREATE TABLE IF NOT EXISTS music_files (
    task_id text PRIMARY KEY REFERENCES music_jobs(task_id),
    track1 bytea NOT NULL,
    track2 bytea NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT now()+interval '30 days'
);
