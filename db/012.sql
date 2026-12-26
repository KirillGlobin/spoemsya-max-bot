ALTER TABLE card_files ADD COLUMN IF NOT EXISTS brief text;
CREATE TABLE IF NOT EXISTS mini_bundles (
    user_id bigint NOT NULL REFERENCES users(user_id),
    id uuid NOT NULL,
    card_request uuid NOT NULL,
    brief text NOT NULL,
    had_photo boolean NOT NULL DEFAULT false,
    song_gift_id bigint REFERENCES gifts(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id,id),
    UNIQUE(user_id,card_request)
);
CREATE INDEX IF NOT EXISTS mini_bundles_song ON mini_bundles(user_id,song_gift_id);
