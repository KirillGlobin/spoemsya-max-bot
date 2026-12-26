CREATE TABLE IF NOT EXISTS card_creation_jobs (
    user_id bigint NOT NULL REFERENCES users(user_id),
    request_id uuid NOT NULL,
    status text NOT NULL DEFAULT 'queued',
    description text,
    photo bytea,
    provider_task text,
    gift_id bigint REFERENCES gifts(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    next_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, request_id)
);
CREATE INDEX IF NOT EXISTS card_creation_queue ON card_creation_jobs(next_at)
    WHERE status IN ('queued', 'sending', 'polling');
CREATE INDEX IF NOT EXISTS card_creation_recent ON card_creation_jobs(created_at);
