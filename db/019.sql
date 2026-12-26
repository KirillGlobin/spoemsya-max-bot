CREATE TABLE IF NOT EXISTS admin_access (
    digest text PRIMARY KEY, uid bigint NOT NULL, purpose text NOT NULL, expires timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS ad_sources (
    tag text PRIMARY KEY, title text NOT NULL, spend numeric(12,2) NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS app_days (
    uid bigint, day date DEFAULT (now() AT TIME ZONE 'Europe/Moscow')::date, PRIMARY KEY(uid,day)
);
CREATE TABLE IF NOT EXISTS song_requests (
    uid bigint, revision int, brief text, style text, bundle uuid, created_at timestamptz DEFAULT now(),
    PRIMARY KEY(uid,revision)
);
CREATE TABLE IF NOT EXISTS dashboard_epoch (singleton boolean PRIMARY KEY DEFAULT true, since date DEFAULT (now() AT TIME ZONE 'Europe/Moscow')::date);
INSERT INTO dashboard_epoch DEFAULT VALUES ON CONFLICT DO NOTHING;
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS credits numeric;
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS checked timestamptz;
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS requested timestamptz;
