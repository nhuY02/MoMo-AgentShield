-- User accounts for email/password sign-up and sign-in on top of trial wallets.

CREATE TABLE agentshield.user_accounts (
    user_id uuid PRIMARY KEY REFERENCES agentshield.users(id),
    email text NOT NULL UNIQUE CHECK (length(trim(email)) BETWEEN 3 AND 254),
    password_hash text NOT NULL CHECK (length(password_hash) >= 32),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

GRANT SELECT, INSERT ON agentshield.user_accounts TO agentshield_runtime;
