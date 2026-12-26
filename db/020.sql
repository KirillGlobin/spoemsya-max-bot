CREATE TABLE IF NOT EXISTS kie_spend (
    task text PRIMARY KEY, uid bigint NOT NULL, kind text NOT NULL,
    created_at timestamptz NOT NULL, credits numeric, checked timestamptz,
    retry_at timestamptz DEFAULT now(), attempts int DEFAULT 0,
    free boolean DEFAULT false, redo boolean DEFAULT false, status text
);
CREATE INDEX IF NOT EXISTS kie_pending ON kie_spend(retry_at) WHERE credits IS NULL;
CREATE TABLE IF NOT EXISTS kie_rates (
    effective date PRIMARY KEY, rub numeric NOT NULL CHECK(rub>0), credits numeric NOT NULL CHECK(credits>0)
);
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS alert_level int DEFAULT 0;
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS attempted timestamptz;
ALTER TABLE dashboard_epoch ADD COLUMN IF NOT EXISTS low_limit int DEFAULT 160;
