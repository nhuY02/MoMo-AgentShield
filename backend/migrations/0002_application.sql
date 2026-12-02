-- Tables the running product needs on top of the phase-zero foundation.

-- Managed PostgreSQL hosts give one login. It may step down to the runtime role.
DO $$ BEGIN
    IF NOT pg_has_role(current_user, 'agentshield_runtime', 'SET') THEN
        EXECUTE format('GRANT agentshield_runtime TO %I', current_user);
    END IF;
END $$;

ALTER TABLE agentshield.offers DROP CONSTRAINT offers_status_check;
ALTER TABLE agentshield.offers ADD CONSTRAINT offers_status_check
    CHECK (status IN ('PENDING','EXECUTED','EXPIRED','REVOKED','REJECTED'));

-- Every visitor reads only their own events. The owner is part of the hashed payload.
ALTER TABLE agentshield.audit_log ADD COLUMN user_id uuid;
CREATE INDEX audit_by_user ON agentshield.audit_log (user_id, sequence);

CREATE OR REPLACE FUNCTION agentshield.append_audit() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, agentshield AS $$
DECLARE head agentshield.audit_chain_head%ROWTYPE;
BEGIN
    SELECT * INTO STRICT head FROM agentshield.audit_chain_head WHERE singleton FOR UPDATE;
    NEW.sequence := head.sequence + 1;
    NEW.id := gen_random_uuid();
    NEW.occurred_at := clock_timestamp();
    NEW.previous_hash := head.entry_hash;
    NEW.hash_payload := jsonb_build_object(
        'sequence', NEW.sequence, 'id', NEW.id, 'occurred_at', NEW.occurred_at,
        'actor_id', NEW.actor_id, 'event_type', NEW.event_type, 'user_id', NEW.user_id,
        'resource_id', NEW.resource_id, 'data', NEW.data
    )::text;
    NEW.entry_hash := encode(sha256(convert_to(NEW.previous_hash || NEW.hash_payload, 'UTF8')), 'hex');
    UPDATE agentshield.audit_chain_head
        SET sequence = NEW.sequence, entry_hash = NEW.entry_hash WHERE singleton;
    RETURN NEW;
END $$;

-- The gateway's verdict on every intent, including blocked ones that never become offers.
CREATE TABLE agentshield.decisions (
    id uuid PRIMARY KEY,
    intent_id uuid NOT NULL,
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    agent_id uuid,
    task_id uuid,
    merchant_id uuid,
    rule_level text NOT NULL CHECK (rule_level IN ('GREEN','YELLOW','RED')),
    llm_level text NOT NULL CHECK (llm_level IN ('GREEN','YELLOW','RED')),
    final_level text NOT NULL CHECK (final_level IN ('GREEN','YELLOW','RED')),
    violations jsonb NOT NULL CHECK (jsonb_typeof(violations) = 'array'),
    checker jsonb NOT NULL CHECK (jsonb_typeof(checker) = 'object'),
    latency jsonb NOT NULL CHECK (jsonb_typeof(latency) = 'object'),
    signed_intent jsonb NOT NULL CHECK (jsonb_typeof(signed_intent) = 'object'),
    assistant_message text NOT NULL DEFAULT '',
    offer_id uuid REFERENCES agentshield.offers(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX decisions_by_user ON agentshield.decisions (user_id, created_at DESC);
CREATE INDEX decisions_by_agent ON agentshield.decisions (agent_id, created_at DESC);

-- Simulated shops. Pages are seeded; traps are private to the visitor who planted them.
CREATE TABLE agentshield.shop_pages (
    merchant_id uuid PRIMARY KEY REFERENCES agentshield.merchants(id),
    template_key text NOT NULL,
    config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object')
);

CREATE TABLE agentshield.shop_traps (
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    merchant_id uuid NOT NULL REFERENCES agentshield.merchants(id),
    config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object'),
    active boolean NOT NULL DEFAULT true,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (user_id, merchant_id)
);

CREATE TABLE agentshield.shop_orders (
    order_ref text PRIMARY KEY,
    merchant_id uuid NOT NULL REFERENCES agentshield.merchants(id),
    user_id uuid NOT NULL REFERENCES agentshield.users(id),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- The simulated assistant runs on the server, so its signing seed lives here, never in a browser.
CREATE TABLE agentshield.assistant_keys (
    agent_id uuid PRIMARY KEY REFERENCES agentshield.agents(id),
    private_seed bytea NOT NULL CHECK (octet_length(private_seed) = 32)
);

CREATE TABLE agentshield.llm_cache (
    cache_key text PRIMARY KEY,
    content text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE agentshield.usage_counters (
    scope text NOT NULL,
    subject text NOT NULL,
    day date NOT NULL,
    used integer NOT NULL DEFAULT 0 CHECK (used >= 0),
    PRIMARY KEY (scope, subject, day)
);

GRANT INSERT (user_id) ON agentshield.audit_log TO agentshield_runtime;
GRANT SELECT, INSERT ON agentshield.decisions, agentshield.shop_orders,
    agentshield.assistant_keys, agentshield.llm_cache
TO agentshield_runtime;
GRANT UPDATE (assistant_message) ON agentshield.decisions TO agentshield_runtime;
GRANT SELECT ON agentshield.shop_pages TO agentshield_runtime;
GRANT SELECT, INSERT, UPDATE ON agentshield.shop_traps, agentshield.usage_counters
TO agentshield_runtime;
