CREATE TABLE guests (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name    text NOT NULL,
    normalized_name text NOT NULL UNIQUE,
    personal_message text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Only a hash of each opaque cookie token is stored. Deleting a guest ends their sessions.
CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    guest_id   uuid REFERENCES guests(id) ON DELETE CASCADE,
    is_admin   boolean NOT NULL DEFAULT false,
    expires_at timestamptz NOT NULL,
    CHECK (is_admin = (guest_id IS NULL))
);

CREATE TABLE rate_limits (
    key          text PRIMARY KEY,
    window_start timestamptz NOT NULL,
    misses       integer NOT NULL
);
