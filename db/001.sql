CREATE TABLE IF NOT EXISTS drafts (
    user_id bigint PRIMARY KEY,
    stage text NOT NULL,
    revision integer NOT NULL,
    history text NOT NULL DEFAULT '',
    style text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS inbox (
    event_key text PRIMARY KEY,
    received_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS outbox (
    id bigserial PRIMARY KEY,
    user_id bigint NOT NULL,
    body jsonb NOT NULL,
    next_attempt timestamptz NOT NULL DEFAULT now(),
    attempts integer NOT NULL DEFAULT 0,
    sent_at timestamptz,
    failed_at timestamptz
);
CREATE INDEX IF NOT EXISTS outbox_pending ON outbox (next_attempt, id)
WHERE sent_at IS NULL AND failed_at IS NULL;
