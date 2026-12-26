-- The MAX user's welcome gift survives media expiration and draft resets.
ALTER TABLE users ADD COLUMN IF NOT EXISTS welcome_bundle_id uuid;
ALTER TABLE users ADD COLUMN IF NOT EXISTS welcome_reserved_at timestamptz;
ALTER TABLE users ADD COLUMN IF NOT EXISTS welcome_completed_at timestamptz;
