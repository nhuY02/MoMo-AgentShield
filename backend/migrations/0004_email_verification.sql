-- Email verification status and one-time 6-digit codes for verify & password reset.

ALTER TABLE agentshield.user_accounts
    ADD COLUMN IF NOT EXISTS email_verified_at timestamptz;

CREATE TABLE agentshield.email_codes (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    email text NOT NULL,
    purpose text NOT NULL CHECK (purpose IN ('VERIFY', 'RESET')),
    code_hash bytea NOT NULL CHECK (octet_length(code_hash) = 32),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX email_codes_lookup_idx
    ON agentshield.email_codes (email, purpose, created_at DESC);

GRANT UPDATE (email_verified_at, password_hash) ON agentshield.user_accounts TO agentshield_runtime;
GRANT SELECT, INSERT, UPDATE ON agentshield.email_codes TO agentshield_runtime;
