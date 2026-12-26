ALTER TABLE music_jobs ADD COLUMN IF NOT EXISTS redo_of text REFERENCES music_jobs(task_id);
ALTER TABLE music_files
    ALTER COLUMN track1 DROP NOT NULL, ALTER COLUMN track2 DROP NOT NULL,
    ALTER COLUMN expires_at SET DEFAULT now()+interval '48 hours',
    ADD COLUMN IF NOT EXISTS object_prefix text UNIQUE,
    ADD COLUMN IF NOT EXISTS payment_id text UNIQUE,
    ADD COLUMN IF NOT EXISTS paid_at timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS music_single_redo ON music_jobs(redo_of)
    WHERE status IN ('queued','sending','polling','unknown','ok');
