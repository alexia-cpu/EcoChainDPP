-- EcoChain DPP API database. Applied at startup; every statement is idempotent.

CREATE TABLE IF NOT EXISTS users (
    user_id        uuid PRIMARY KEY,
    email          text NOT NULL UNIQUE,
    display_name   text NOT NULL,
    account_type   text NOT NULL,
    roles          text[] NOT NULL,
    entity_id      uuid,
    wallet_address text,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS entities (
    entity_id     uuid PRIMARY KEY,
    name          text NOT NULL,
    roles         text[] NOT NULL,
    registered_id text NOT NULL DEFAULT '',
    did           text NOT NULL,
    eth_address   text NOT NULL,
    location      text NOT NULL DEFAULT '',
    active        boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS recycling_sessions (
    session_id uuid PRIMARY KEY,
    point_id   uuid NOT NULL,
    citizen_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    closed_at  timestamptz
);

CREATE TABLE IF NOT EXISTS deposits (
    deposit_id     uuid PRIMARY KEY,
    product_id     text NOT NULL,
    dpp_id         uuid,
    citizen_id     uuid NOT NULL,
    point_id       uuid NOT NULL,
    result         text NOT NULL,
    reasons        text[] NOT NULL DEFAULT '{}',
    classification jsonb,
    reward_status  text,
    reward_amount  text,
    reward_tx_hash text,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS deposits_citizen ON deposits (citizen_id, created_at DESC, deposit_id DESC);

CREATE TABLE IF NOT EXISTS dpps (
    dpp_id       uuid PRIMARY KEY,
    product_id   text NOT NULL UNIQUE,
    batch_number text NOT NULL DEFAULT '',
    status       text NOT NULL,
    created_at   timestamptz NOT NULL,
    updated_at   timestamptz
);

CREATE TABLE IF NOT EXISTS dpp_versions (
    dpp_id            uuid NOT NULL REFERENCES dpps (dpp_id),
    version           integer NOT NULL,
    credential        text NOT NULL,
    credential_digest text NOT NULL,
    decoded           jsonb NOT NULL,
    issuer            text NOT NULL,
    valid_from        timestamptz NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    superseded_at     timestamptz,
    anchor_tx_hash    text,
    PRIMARY KEY (dpp_id, version)
);
