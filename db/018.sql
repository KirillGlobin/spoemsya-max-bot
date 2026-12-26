CREATE TABLE IF NOT EXISTS mini_admin (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    user_id bigint UNIQUE,
    invite_hash text,
    expires_at timestamptz
);

CREATE TABLE IF NOT EXISTS mini_visitors (
    user_id bigint PRIMARY KEY,
    first_open timestamptz NOT NULL DEFAULT now(),
    last_open timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL,
    returned_at timestamptz
);
CREATE INDEX IF NOT EXISTS mini_visitors_first ON mini_visitors(first_open);

CREATE TABLE IF NOT EXISTS mini_choices (
    user_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('song','card','pair','pack','share')),
    chosen_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS mini_choices_by_user ON mini_choices(user_id, chosen_at);
