CREATE TABLE IF NOT EXISTS card_packs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id bigint NOT NULL REFERENCES users(user_id),
    remaining integer NOT NULL CHECK (remaining BETWEEN 0 AND 4),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS card_packs_active ON card_packs(user_id) WHERE remaining>0;
ALTER TABLE card_creation_jobs ADD COLUMN IF NOT EXISTS pack_id uuid REFERENCES card_packs(id);
