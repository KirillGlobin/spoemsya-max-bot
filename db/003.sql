CREATE TABLE IF NOT EXISTS ai_jobs (
    user_id bigint NOT NULL REFERENCES drafts(user_id),
    revision integer NOT NULL,
    kind text NOT NULL,
    model text NOT NULL,
    audio_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    status text,
    usage_data jsonb,
    PRIMARY KEY(user_id,revision)
);
CREATE INDEX IF NOT EXISTS ai_pending ON ai_jobs(created_at) WHERE finished_at IS NULL;
CREATE INDEX IF NOT EXISTS ai_daily ON ai_jobs(created_at);