ALTER TABLE drafts ADD COLUMN IF NOT EXISTS data jsonb NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS gifts (
    id bigserial PRIMARY KEY,
    user_id bigint NOT NULL,
    delivery_key text UNIQUE NOT NULL,
    label text NOT NULL,
    assets jsonb NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '30 days')
);
CREATE INDEX IF NOT EXISTS gifts_owner ON gifts(user_id, id DESC);