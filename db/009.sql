CREATE TABLE IF NOT EXISTS card_files (
    user_id bigint NOT NULL REFERENCES users(user_id),
    request_id uuid NOT NULL,
    object_key text NOT NULL UNIQUE,
    gift_id bigint UNIQUE REFERENCES gifts(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '30 days',
    PRIMARY KEY (user_id, request_id)
);
CREATE INDEX IF NOT EXISTS card_files_expiry ON card_files(expires_at);
