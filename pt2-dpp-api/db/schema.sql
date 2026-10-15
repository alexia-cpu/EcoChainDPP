-- EcoChain DPP — esquema PostgreSQL (PT2) v0.3.0 (alineado con UNTP)
-- Requiere PostgreSQL >= 13 (gen_random_uuid en core).

CREATE TYPE user_role        AS ENUM ('CITIZEN','MANUFACTURER','LOGISTICS','RETAILER','RECYCLING_POINT','ADMIN');
CREATE TYPE entity_type      AS ENUM ('MANUFACTURER','LOGISTICS','RETAILER','RECYCLING_POINT');
CREATE TYPE lifecycle_status AS ENUM ('MANUFACTURED','IN_TRANSIT','IN_STORE','SOLD','REUSED','RECYCLED');
CREATE TYPE lifecycle_event  AS ENUM ('SHIPPED','RECEIVED','SOLD','REUSED','RECYCLED');
CREATE TYPE deposit_result   AS ENUM ('ACCEPTED','REJECTED');
CREATE TYPE reward_status    AS ENUM ('PENDING','CONFIRMED','FAILED');

-- Entidades de la cadena. Cada una tiene un did:web alojado por la plataforma.
CREATE TABLE entities (
    entity_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name          TEXT        NOT NULL,
    type          entity_type NOT NULL,
    registered_id TEXT,                                 -- NIF/CIF
    did           TEXT        NOT NULL UNIQUE,          -- did:web:api.ecochain.local:v1:entities:{entity_id}
    public_jwk    JSONB       NOT NULL,                 -- clave pública secp256k1 (solo pública)
    eth_address   CHAR(42)    NOT NULL UNIQUE,          -- derivada de public_jwk (lowercase)
    location      TEXT,
    active        BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (did = 'did:web:api.ecochain.local:v1:entities:' || entity_id::text),
    CHECK (eth_address ~ '^0x[0-9a-f]{40}$'),
    CHECK (public_jwk->>'kty' = 'EC' AND public_jwk->>'crv' = 'secp256k1' AND NOT public_jwk ? 'd')
);

CREATE TABLE users (
    user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email          TEXT        NOT NULL UNIQUE,
    password_hash  TEXT        NOT NULL,                -- argon2id
    display_name   TEXT        NOT NULL,
    role           user_role   NOT NULL,
    entity_id      UUID REFERENCES entities(entity_id),
    wallet_address CHAR(42),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((role IN ('CITIZEN','ADMIN')) = (entity_id IS NULL)),
    CHECK (wallet_address IS NULL OR wallet_address ~ '^0x[0-9a-f]{40}$')
);

CREATE TABLE refresh_tokens (
    token_hash  CHAR(64) PRIMARY KEY,                  -- sha256 hex
    user_id     UUID        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked_at  TIMESTAMPTZ
);

-- DPP: identidad del envase y estado actual
CREATE TABLE dpps (
    dpp_id            UUID PRIMARY KEY,                -- = credentialSubject.itemNumber
    product_id        TEXT        NOT NULL UNIQUE,     -- = credentialSubject.id (contenido del QR)
    manufacturer_id   UUID        NOT NULL REFERENCES entities(entity_id),
    batch_number      TEXT        NOT NULL,
    packaging_type    TEXT        NOT NULL,            -- de la versión vigente (para el cruce con ML)
    current_version   INTEGER     NOT NULL DEFAULT 1,
    status            lifecycle_status NOT NULL DEFAULT 'MANUFACTURED',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (product_id = 'https://id.ecochain.local/dpp/' || dpp_id::text)
);
CREATE INDEX dpps_manufacturer_batch_idx ON dpps (manufacturer_id, batch_number);
CREATE INDEX dpps_status_idx ON dpps (status);

-- Versiones de la credencial: se guarda TAL CUAL (UNTP: re-serializar invalida la firma).
-- "Actualizar" un DPP = insertar una versión nueva y marcar la anterior como sustituida.
CREATE TABLE dpp_credentials (
    dpp_id            UUID        NOT NULL REFERENCES dpps(dpp_id),
    version           INTEGER     NOT NULL CHECK (version >= 1),
    issuer_did        TEXT        NOT NULL,
    credential_jwt    TEXT        NOT NULL,            -- application/vc+jwt original
    credential_digest CHAR(66)    NOT NULL UNIQUE,     -- 0x + sha256(credential_jwt); se ancla on-chain
    document          JSONB       NOT NULL,            -- payload decodificado, solo para consultas
    valid_from        TIMESTAMPTZ NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    superseded_at     TIMESTAMPTZ,                     -- NULL = versión vigente
    anchor_tx_hash    CHAR(66),
    PRIMARY KEY (dpp_id, version)
);
-- Como mucho una versión vigente por DPP
CREATE UNIQUE INDEX one_current_credential_per_dpp
    ON dpp_credentials (dpp_id) WHERE superseded_at IS NULL;

-- Una versión firmada es inmutable: solo se puede rellenar una vez superseded_at y anchor_tx_hash
CREATE FUNCTION dpp_credentials_immutable() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Las versiones de un DPP no se pueden borrar';
    END IF;
    IF (to_jsonb(NEW) - 'superseded_at' - 'anchor_tx_hash') <> (to_jsonb(OLD) - 'superseded_at' - 'anchor_tx_hash')
       OR (OLD.superseded_at  IS NOT NULL AND NEW.superseded_at  IS DISTINCT FROM OLD.superseded_at)
       OR (OLD.anchor_tx_hash IS NOT NULL AND NEW.anchor_tx_hash IS DISTINCT FROM OLD.anchor_tx_hash) THEN
        RAISE EXCEPTION 'La credencial % v% no se puede modificar', OLD.dpp_id, OLD.version;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER dpp_credentials_immutable_trg
    BEFORE UPDATE OR DELETE ON dpp_credentials FOR EACH ROW EXECUTE FUNCTION dpp_credentials_immutable();

-- El envase y su fabricante no cambian nunca
CREATE FUNCTION dpps_identity_immutable() RETURNS trigger AS $$
BEGIN
    IF NEW.product_id IS DISTINCT FROM OLD.product_id
       OR NEW.manufacturer_id IS DISTINCT FROM OLD.manufacturer_id THEN
        RAISE EXCEPTION 'La identidad del DPP % no se puede modificar', OLD.dpp_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER dpps_identity_immutable_trg
    BEFORE UPDATE ON dpps FOR EACH ROW EXECUTE FUNCTION dpps_identity_immutable();

-- Historial de ciclo de vida (append-only), con el evento EPCIS 2.0 completo
CREATE TABLE lifecycle_events (
    event_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dpp_id          UUID             NOT NULL REFERENCES dpps(dpp_id),
    type            lifecycle_event  NOT NULL,
    actor_entity_id UUID             NOT NULL REFERENCES entities(entity_id),
    previous_status lifecycle_status NOT NULL,
    new_status      lifecycle_status NOT NULL,
    epcis_event     JSONB            NOT NULL,         -- ObjectEvent (bizStep, disposition, readPoint…)
    occurred_at     TIMESTAMPTZ      NOT NULL,         -- = epcis_event.eventTime
    read_point      TEXT             NOT NULL,         -- UNTP DTE: lugar y hora obligatorios
    recorded_at     TIMESTAMPTZ      NOT NULL DEFAULT now(),
    tx_hash         CHAR(66),
    CHECK (epcis_event->>'type' = 'ObjectEvent')
);
CREATE INDEX lifecycle_events_dpp_idx ON lifecycle_events (dpp_id, occurred_at);

CREATE FUNCTION forbid_update_delete() RETURNS trigger AS $$
BEGIN
    -- Solo se permite rellenar tx_hash cuando PT5 confirma la transacción
    IF TG_OP = 'UPDATE' AND (to_jsonb(NEW) - 'tx_hash') = (to_jsonb(OLD) - 'tx_hash') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'lifecycle_events es append-only';
END $$ LANGUAGE plpgsql;

CREATE TRIGGER lifecycle_events_append_only
    BEFORE UPDATE OR DELETE ON lifecycle_events FOR EACH ROW EXECUTE FUNCTION forbid_update_delete();

CREATE TABLE recycling_sessions (
    session_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    citizen_id  UUID        NOT NULL REFERENCES users(user_id),
    point_id    UUID        NOT NULL REFERENCES entities(entity_id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    closed_at   TIMESTAMPTZ
);
CREATE UNIQUE INDEX one_open_session_per_citizen
    ON recycling_sessions (citizen_id) WHERE closed_at IS NULL;

CREATE TABLE deposits (
    deposit_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key UUID           NOT NULL UNIQUE,
    session_id      UUID           NOT NULL REFERENCES recycling_sessions(session_id),
    product_id      TEXT           NOT NULL,           -- contenido del QR tal cual
    dpp_id          UUID REFERENCES dpps(dpp_id),      -- NULL si DPP_NOT_FOUND
    citizen_id      UUID           NOT NULL REFERENCES users(user_id),
    point_id        UUID           NOT NULL REFERENCES entities(entity_id),
    result          deposit_result NOT NULL,
    reasons         TEXT[]         NOT NULL DEFAULT '{}',
    ml_type         TEXT           NOT NULL,
    ml_confidence   NUMERIC(5,4)   NOT NULL,
    ml_model        TEXT           NOT NULL,
    image_ref       TEXT,
    reward_status   reward_status,
    reward_amount   NUMERIC(78,0),
    reward_tx_hash  CHAR(66),
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CHECK (result = 'REJECTED' OR (dpp_id IS NOT NULL AND reward_status IS NOT NULL))
);
CREATE INDEX deposits_citizen_idx ON deposits (citizen_id, created_at DESC);
-- Anti-doble reciclaje a nivel de BD: solo un depósito aceptado por DPP
CREATE UNIQUE INDEX one_accepted_deposit_per_dpp
    ON deposits (dpp_id) WHERE result = 'ACCEPTED';
