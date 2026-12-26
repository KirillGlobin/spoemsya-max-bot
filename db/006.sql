CREATE TABLE IF NOT EXISTS users (
    user_id bigint PRIMARY KEY,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    CHECK (last_seen_at >= first_seen_at)
);
CREATE INDEX IF NOT EXISTS users_last_seen ON users(last_seen_at);

-- Reconstruct activity from accepted MAX events, falling back to the latest draft.
WITH activity AS (
    SELECT split_part(event_key, ':', 2)::bigint AS user_id,
           min(received_at) AS first_seen, max(received_at) AS last_seen
    FROM inbox
    WHERE event_key ~ '^(bot_started|message_created|message_callback):[0-9]+:'
    GROUP BY 1
)
INSERT INTO users(user_id, first_seen_at, last_seen_at)
SELECT user_id, coalesce(first_seen, updated_at), coalesce(last_seen, updated_at)
FROM drafts FULL JOIN activity USING (user_id)
ON CONFLICT DO NOTHING;
