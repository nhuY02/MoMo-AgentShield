-- Sliding-window failed login tracking for brute-force rate limiting (C6).

CREATE TABLE IF NOT EXISTS agentshield.login_attempts (
    id uuid PRIMARY KEY,
    subject text NOT NULL,
    attempted_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX IF NOT EXISTS login_attempts_subject_time_idx
    ON agentshield.login_attempts (subject, attempted_at DESC);

GRANT SELECT, INSERT, DELETE ON agentshield.login_attempts TO agentshield_runtime;
