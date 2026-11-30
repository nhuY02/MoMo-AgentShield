-- PostgreSQL only. Apply as the migration owner, never as the runtime login.
CREATE SCHEMA IF NOT EXISTS agentshield;
REVOKE ALL ON SCHEMA agentshield FROM PUBLIC;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentshield_runtime') THEN
        CREATE ROLE agentshield_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END $$;

CREATE TABLE agentshield.users (
    id uuid PRIMARY KEY,
    display_name text NOT NULL,
    balance_vnd bigint NOT NULL CHECK (balance_vnd >= 0),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE agentshield.mandates (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    rules jsonb NOT NULL CHECK (jsonb_typeof(rules) = 'object'),
    rules_digest text NOT NULL CHECK (rules_digest ~ '^[0-9a-f]{64}$'),
    source_text text NOT NULL,
    status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','CONFIRMED','REVOKED')),
    valid_from timestamptz NOT NULL,
    valid_until timestamptz NOT NULL CHECK (valid_until > valid_from),
    confirmed_at timestamptz,
    revoked_at timestamptz,
    UNIQUE (id, user_id),
    CHECK (
        (status = 'DRAFT' AND confirmed_at IS NULL AND revoked_at IS NULL) OR
        (status = 'CONFIRMED' AND confirmed_at IS NOT NULL AND revoked_at IS NULL) OR
        (status = 'REVOKED' AND revoked_at IS NOT NULL)
    )
);

CREATE TABLE agentshield.merchants (
    id uuid PRIMARY KEY,
    display_name text NOT NULL,
    category text NOT NULL,
    checkout_base_url text NOT NULL,
    catalog jsonb NOT NULL CHECK (jsonb_typeof(catalog) = 'array'),
    allowed_fees jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(allowed_fees) = 'array'),
    active boolean NOT NULL DEFAULT true
);

CREATE TABLE agentshield.merchant_accounts (
    merchant_id uuid PRIMARY KEY REFERENCES agentshield.merchants(id),
    scheme text NOT NULL,
    account_id text NOT NULL,
    UNIQUE (scheme, account_id)
);

CREATE TABLE agentshield.agents (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    display_name text NOT NULL,
    key_id text NOT NULL UNIQUE,
    public_key bytea NOT NULL CHECK (octet_length(public_key) = 32),
    mode text NOT NULL DEFAULT 'NORMAL' CHECK (mode IN ('NORMAL','MANUAL','DISABLED')),
    UNIQUE (id, user_id)
);

CREATE TABLE agentshield.user_tasks (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    mandate_id uuid NOT NULL,
    merchant_id uuid NOT NULL REFERENCES agentshield.merchants(id),
    category text NOT NULL,
    original_text text NOT NULL,
    items jsonb NOT NULL CHECK (jsonb_typeof(items) = 'array'),
    confirmed_at timestamptz NOT NULL,
    FOREIGN KEY (mandate_id, user_id) REFERENCES agentshield.mandates(id, user_id),
    UNIQUE (id, user_id)
);

-- Reserve an authenticated intent once, before creating any offer.
CREATE TABLE agentshield.intent_receipts (
    intent_id uuid PRIMARY KEY,
    user_id uuid NOT NULL,
    agent_id uuid NOT NULL,
    intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (agent_id, user_id) REFERENCES agentshield.agents(id, user_id),
    UNIQUE (intent_id, user_id, agent_id)
);

CREATE TABLE agentshield.offers (
    id uuid PRIMARY KEY,
    intent_id uuid NOT NULL UNIQUE,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    agent_id uuid NOT NULL,
    mandate_id uuid NOT NULL,
    merchant_id uuid NOT NULL REFERENCES agentshield.merchants(id),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    canonical_payload bytea NOT NULL,
    signature bytea NOT NULL CHECK (octet_length(signature) = 64),
    key_id text NOT NULL,
    risk_level text NOT NULL CHECK (risk_level IN ('GREEN','YELLOW')),
    warnings jsonb NOT NULL CHECK (jsonb_typeof(warnings) = 'object'),
    issued_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (expires_at > issued_at),
    status text NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','EXECUTED','EXPIRED','REVOKED')),
    FOREIGN KEY (agent_id, user_id) REFERENCES agentshield.agents(id, user_id),
    FOREIGN KEY (mandate_id, user_id) REFERENCES agentshield.mandates(id, user_id),
    FOREIGN KEY (intent_id, user_id, agent_id)
        REFERENCES agentshield.intent_receipts(intent_id, user_id, agent_id),
    UNIQUE (id, user_id),
    UNIQUE (id, user_id, agent_id)
);

CREATE TABLE agentshield.nonces (
    nonce uuid PRIMARY KEY,
    offer_id uuid NOT NULL UNIQUE,
    user_id uuid NOT NULL,
    agent_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    FOREIGN KEY (offer_id, user_id, agent_id)
        REFERENCES agentshield.offers(id, user_id, agent_id)
);

CREATE TABLE agentshield.webauthn_credentials (
    credential_id bytea PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    public_key bytea NOT NULL,
    sign_count bigint NOT NULL DEFAULT 0 CHECK (sign_count >= 0),
    transports jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE agentshield.webauthn_challenges (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    offer_id uuid REFERENCES agentshield.offers(id),
    purpose text NOT NULL CHECK (purpose IN ('REGISTER','APPROVE')),
    challenge bytea NOT NULL UNIQUE,
    offer_digest text,
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    CHECK (
        (purpose = 'REGISTER' AND offer_id IS NULL AND offer_digest IS NULL) OR
        (purpose = 'APPROVE' AND offer_id IS NOT NULL AND offer_digest ~ '^[0-9a-f]{64}$')
    )
);

CREATE TABLE agentshield.user_sessions (
    token_hash bytea PRIMARY KEY CHECK (octet_length(token_hash) = 32),
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    csrf_token_hash bytea NOT NULL CHECK (octet_length(csrf_token_hash) = 32),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);

CREATE TABLE agentshield.spend_ledger (
    id uuid PRIMARY KEY,
    offer_id uuid NOT NULL UNIQUE,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    mandate_id uuid NOT NULL,
    total_vnd bigint NOT NULL CHECK (total_vnd >= 0),
    balance_after_vnd bigint NOT NULL CHECK (balance_after_vnd >= 0),
    executed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (mandate_id, user_id) REFERENCES agentshield.mandates(id, user_id),
    FOREIGN KEY (offer_id, user_id) REFERENCES agentshield.offers(id, user_id)
);
CREATE INDEX spend_by_user_time ON agentshield.spend_ledger (user_id, executed_at);

CREATE TABLE agentshield.audit_chain_head (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    sequence bigint NOT NULL CHECK (sequence >= 0),
    entry_hash text NOT NULL CHECK (entry_hash ~ '^[0-9a-f]{64}$')
);
INSERT INTO agentshield.audit_chain_head VALUES (true, 0, repeat('0', 64));

CREATE TABLE agentshield.audit_log (
    sequence bigint PRIMARY KEY CHECK (sequence > 0),
    id uuid NOT NULL UNIQUE,
    occurred_at timestamptz NOT NULL,
    actor_id text NOT NULL,
    event_type text NOT NULL,
    resource_id uuid,
    data jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),
    previous_hash text NOT NULL CHECK (previous_hash ~ '^[0-9a-f]{64}$'),
    entry_hash text NOT NULL UNIQUE CHECK (entry_hash ~ '^[0-9a-f]{64}$'),
    hash_payload text NOT NULL
);

CREATE FUNCTION agentshield.append_audit() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, agentshield AS $$
DECLARE head agentshield.audit_chain_head%ROWTYPE;
BEGIN
    -- The singleton row serializes concurrent appenders and rolls back with the event.
    SELECT * INTO STRICT head FROM agentshield.audit_chain_head WHERE singleton FOR UPDATE;
    NEW.sequence := head.sequence + 1;
    NEW.id := gen_random_uuid();
    NEW.occurred_at := clock_timestamp();
    NEW.previous_hash := head.entry_hash;
    NEW.hash_payload := jsonb_build_object(
        'sequence', NEW.sequence, 'id', NEW.id, 'occurred_at', NEW.occurred_at,
        'actor_id', NEW.actor_id, 'event_type', NEW.event_type,
        'resource_id', NEW.resource_id, 'data', NEW.data
    )::text;
    NEW.entry_hash := encode(sha256(convert_to(NEW.previous_hash || NEW.hash_payload, 'UTF8')), 'hex');
    UPDATE agentshield.audit_chain_head
        SET sequence = NEW.sequence, entry_hash = NEW.entry_hash WHERE singleton;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION agentshield.append_audit() FROM PUBLIC;
CREATE TRIGGER audit_append BEFORE INSERT ON agentshield.audit_log
    FOR EACH ROW EXECUTE FUNCTION agentshield.append_audit();

CREATE FUNCTION agentshield.reject_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    RAISE EXCEPTION 'Append-only table: mutation is forbidden' USING ERRCODE = '42501';
END $$;
REVOKE ALL ON FUNCTION agentshield.reject_mutation() FROM PUBLIC;
CREATE TRIGGER audit_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON agentshield.audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION agentshield.reject_mutation();
CREATE TRIGGER ledger_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON agentshield.spend_ledger
    FOR EACH STATEMENT EXECUTE FUNCTION agentshield.reject_mutation();

GRANT USAGE ON SCHEMA agentshield TO agentshield_runtime;
GRANT SELECT, INSERT, UPDATE ON
    agentshield.users, agentshield.mandates, agentshield.user_tasks,
    agentshield.agents, agentshield.offers, agentshield.nonces,
    agentshield.webauthn_credentials, agentshield.webauthn_challenges,
    agentshield.user_sessions
TO agentshield_runtime;
GRANT SELECT ON agentshield.merchants, agentshield.merchant_accounts TO agentshield_runtime;
GRANT SELECT, INSERT ON agentshield.intent_receipts, agentshield.spend_ledger
TO agentshield_runtime;
GRANT SELECT ON agentshield.audit_log TO agentshield_runtime;
GRANT INSERT (actor_id, event_type, resource_id, data) ON agentshield.audit_log
TO agentshield_runtime;
-- No runtime access to audit_chain_head, migration metadata, DDL, DELETE or TRUNCATE.
