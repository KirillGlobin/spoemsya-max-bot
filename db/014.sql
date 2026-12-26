ALTER TABLE mini_bundles ADD COLUMN IF NOT EXISTS share_token uuid;
CREATE UNIQUE INDEX IF NOT EXISTS mini_bundles_share_token ON mini_bundles(share_token) WHERE share_token IS NOT NULL;
