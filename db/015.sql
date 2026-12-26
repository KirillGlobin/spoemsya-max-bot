ALTER TABLE mini_bundles ADD COLUMN IF NOT EXISTS notified_at timestamptz;
ALTER TABLE mini_bundles ADD COLUMN IF NOT EXISTS replay_at timestamptz;
