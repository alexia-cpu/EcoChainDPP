-- EcoChain DPP — esquema PostgreSQL (PT2) v0.4.0 (alineado con UNTP)
-- Requiere PostgreSQL >= 13 (gen_random_uuid en core).

CREATE TYPE account_type     AS ENUM ('CITIZEN','ENTITY','ADMIN');
CREATE TYPE entity_role      AS ENUM ('MANUFACTURER','LOGISTICS','RETAILER','RECYCLING_POINT');
CREATE TYPE lifecycle_status AS ENUM ('MANUFACTURED','IN_TRANSIT','IN_STORE','SOLD','REUSED','RECYCLED');
CREATE TYPE lifecycle_event  AS ENUM ('SHIPPED','RECEIVED','SOLD','REUSED','RECYCLED');
CREATE TYPE deposit_result   AS ENUM ('ACCEPTED','REJECTED');
CREATE TYPE reward_status    AS ENUM ('PENDING','CONFIRMED','FAILED');

-- true si el array no tiene elementos repetidos (los CHECK no admiten subconsultas)
CREATE FUNCTION no_duplicates(anyarray) RETURNS boolean AS $$
    SELECT cardinality($1) = (SELECT count(DISTINCT x) FROM unnest($1) AS x)
$$ LANGUAGE sql IMMUTABLE;

-- Entidades de la cadena. Cada una tiene un did:web alojado por la plataforma.
-- Una misma empresa puede tener varias funciones (p. ej. fabricante y logística).
CREATE TABLE entities (
    entity_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name          TEXT          NOT NULL,
    roles         entity_role[] NOT NULL,
    registered_id TEXT,                                 -- NIF/CIF
    did           TEXT        NOT NULL UNIQUE,          -- did:web:api.ecochain.local:v1:entities:{entity_id}
    public_jwk    JSONB       NOT NULL,                 -- clave pública secp256k1 (solo pública)
    eth_address   CHAR(42)    NOT NULL UNIQUE,          -- derivada de public_jwk (lowercase); emisor de confianza on-chain (setIssuer)
    chain_account CHAR(42)    UNIQUE,                   -- cuenta de empresa del contrato (setCompany); NULL hasta darla de alta on-chain
    location      TEXT,
    active        BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (cardinality(roles) >= 1 AND no_duplicates(roles)),
    CHECK (did = 'did:web:api.ecochain.local:v1:entities:' || entity_id::text),
    CHECK (eth_address ~ '^0x[0-9a-f]{40}$'),
    CHECK (chain_account ~ '^0x[0-9a-f]{40}$'),
    CHECK (chain_account <> eth_address),                -- la clave de firma no se usa para transacciones
    CHECK (public_jwk->>'kty' = 'EC' AND public_jwk->>'crv' = 'secp256k1' AND NOT public_jwk ? 'd')
);

CREATE TABLE users (
    user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email          TEXT        NOT NULL UNIQUE,
    password_hash  TEXT        NOT NULL,                -- argon2id
    display_name   TEXT        NOT NULL,
    account_type   account_type NOT NULL,
    entity_id      UUID REFERENCES entities(entity_id),  -- sus roles son los de la entidad
    wallet_address CHAR(42),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((account_type = 'ENTITY') = (entity_id IS NOT NULL)),
    CHECK (wallet_address IS NULL OR wallet_address ~ '^0x[0-9a-f]{40}$')
);

CREATE TABLE refresh_tokens (
    token_hash  CHAR(64) PRIMARY KEY,                  -- sha256 hex
    user_id     UUID        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked_at  TIMESTAMPTZ
);

-- Roles efectivos de cada usuario (lo que va en el claim `roles` del token)
CREATE VIEW user_roles AS
SELECT u.user_id,
       CASE u.account_type
           WHEN 'CITIZEN' THEN ARRAY['CITIZEN']
           WHEN 'ADMIN'   THEN ARRAY['ADMIN']
           ELSE e.roles::text[]
       END AS roles
FROM users u LEFT JOIN entities e ON e.entity_id = u.entity_id;

-- Lanza un error si la entidad no tiene el rol pedido
CREATE FUNCTION require_entity_role(p_entity UUID, p_role entity_role) RETURNS void AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM entities WHERE entity_id = p_entity AND p_role = ANY(roles)) THEN
        RAISE EXCEPTION 'La entidad % no tiene el rol %', p_entity, p_role;
    END IF;
END $$ LANGUAGE plpgsql;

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
    -- El QR del envase: {ID_BASE_URL}/dpp/{dpp_id}. El dominio es configurable (app/config.py) y la
    -- API exige el suyo al registrar; aquí solo se comprueba la forma (migración 0008).
    CONSTRAINT dpps_product_id_check CHECK (product_id LIKE 'https://%/dpp/' || dpp_id::text)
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

-- Solo una entidad con rol MANUFACTURER puede ser fabricante de un DPP
CREATE FUNCTION dpps_manufacturer_role() RETURNS trigger AS $$
BEGIN
    PERFORM require_entity_role(NEW.manufacturer_id, 'MANUFACTURER');
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER dpps_manufacturer_role_trg
    BEFORE INSERT ON dpps FOR EACH ROW EXECUTE FUNCTION dpps_manufacturer_role();

-- Historial de ciclo de vida (append-only). Cada evento es un DTE de UNTP: una credencial
-- firmada (se guarda TAL CUAL) que envuelve un ObjectEvent EPCIS 2.0.
-- La firma la entidad que actúa; el de reciclaje lo firma la plataforma.
CREATE TABLE lifecycle_events (
    event_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dpp_id            UUID             NOT NULL REFERENCES dpps(dpp_id),
    type              lifecycle_event  NOT NULL,
    actor_entity_id   UUID             NOT NULL REFERENCES entities(entity_id),
    issuer_did        TEXT             NOT NULL,       -- DID de la entidad o did:web:api.ecochain.local:v1:platform
    previous_status   lifecycle_status NOT NULL,
    new_status        lifecycle_status NOT NULL,
    credential_jwt    TEXT             NOT NULL,       -- DTE original (application/vc+jwt)
    credential_digest CHAR(66)         NOT NULL UNIQUE,-- 0x + sha256(credential_jwt)
    epcis_event       JSONB            NOT NULL,       -- ObjectEvent decodificado, solo para consultas
    occurred_at       TIMESTAMPTZ      NOT NULL,       -- = epcis_event.eventTime
    read_point        TEXT             NOT NULL,       -- UNTP DTE: lugar y hora obligatorios
    recorded_at       TIMESTAMPTZ      NOT NULL DEFAULT now(),
    tx_hash           CHAR(66),
    CHECK (epcis_event->>'type' = 'ObjectEvent'),
    CHECK (issuer_did = 'did:web:api.ecochain.local:v1:entities:' || actor_entity_id::text
           OR (type = 'RECYCLED' AND issuer_did = 'did:web:api.ecochain.local:v1:platform'))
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

-- El punto de una sesión de reciclaje debe tener rol RECYCLING_POINT
CREATE FUNCTION sessions_point_role() RETURNS trigger AS $$
BEGIN
    PERFORM require_entity_role(NEW.point_id, 'RECYCLING_POINT');
    RETURN NEW;
END $$ LANGUAGE plpgsql;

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
CREATE TRIGGER sessions_point_role_trg
    BEFORE INSERT ON recycling_sessions FOR EACH ROW EXECUTE FUNCTION sessions_point_role();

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

-- BEGIN chain_jobs (la migración 0006 aplica este bloque tal cual en las BD que ya existían)
-- Cola de trabajos con la blockchain de PT5 (patrón outbox transaccional). Cada escritura que hay
-- que llevar a la cadena se apunta aquí en la MISMA transacción que el dato (el DPP, el evento, el
-- depósito...), así que nunca se pierde ni se duplica aunque la red esté parada o la API se reinicie.
-- Un proceso aparte (app/blockchain.py) los envía en orden y guarda el resultado: el tx_hash en la
-- fila del dato y el estado aquí. La BD es la fuente de la verdad; la cadena, el ancla pública.
CREATE TYPE chain_job_kind AS ENUM ('REGISTER_ENTITY','DEACTIVATE_ENTITY','ANCHOR','RECORD_RECYCLING');

CREATE TABLE chain_jobs (
    job_id             BIGSERIAL PRIMARY KEY,           -- orden de envío
    kind               chain_job_kind NOT NULL,
    entity_id          UUID REFERENCES entities(entity_id),     -- REGISTER/DEACTIVATE_ENTITY
    dpp_id             UUID REFERENCES dpps(dpp_id),            -- ANCHOR y RECORD_RECYCLING
    credential_version INTEGER,                                 -- ANCHOR de una versión del DPP
    event_id           UUID REFERENCES lifecycle_events(event_id), -- ANCHOR de un evento (DTE)
    deposit_id         UUID REFERENCES deposits(deposit_id),    -- RECORD_RECYCLING
    step               INTEGER CHECK (step BETWEEN 1 AND 65535), -- etapa del envase (version del contrato, uint16)
    step_type          TEXT CHECK (step_type IN ('DPP_ISSUED','DPP_VERSION','SHIPPED','RECEIVED','SOLD','REUSED','RECYCLED')),
    status             reward_status NOT NULL DEFAULT 'PENDING',
    attempts           INTEGER     NOT NULL DEFAULT 0,          -- intentos con la red caída
    last_error         TEXT,
    tx_hash            CHAR(66),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (kind NOT IN ('REGISTER_ENTITY','DEACTIVATE_ENTITY') OR entity_id IS NOT NULL),
    CHECK (kind <> 'ANCHOR' OR (dpp_id IS NOT NULL AND step IS NOT NULL AND step_type IS NOT NULL
                                AND (credential_version IS NULL) <> (event_id IS NULL))),
    CHECK (kind <> 'RECORD_RECYCLING' OR (dpp_id IS NOT NULL AND deposit_id IS NOT NULL))
);
-- Cada etapa de un envase se ancla una sola vez
CREATE UNIQUE INDEX chain_jobs_one_anchor_per_step ON chain_jobs (dpp_id, step) WHERE kind = 'ANCHOR';
CREATE INDEX chain_jobs_pending_idx ON chain_jobs (job_id) WHERE status = 'PENDING';
-- END chain_jobs
