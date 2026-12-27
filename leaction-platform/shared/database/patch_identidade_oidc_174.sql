-- Prompt 174: emissor OIDC, acessos do Chamelleon, convite, OTP e outbox de identidade.
-- Idempotente.

CREATE TABLE IF NOT EXISTS oidc_payloads (
    type         TEXT NOT NULL,
    id           TEXT NOT NULL,
    payload      JSONB NOT NULL,
    grant_id     TEXT,
    user_code    TEXT,
    uid          TEXT,
    expires_at   TIMESTAMPTZ,
    consumed_at  TIMESTAMPTZ,
    PRIMARY KEY (type, id)
);

CREATE INDEX IF NOT EXISTS idx_oidc_payloads_grant ON oidc_payloads (grant_id);
CREATE INDEX IF NOT EXISTS idx_oidc_payloads_uid ON oidc_payloads (uid);
CREATE INDEX IF NOT EXISTS idx_oidc_payloads_user_code ON oidc_payloads (user_code);
CREATE INDEX IF NOT EXISTS idx_oidc_payloads_expires ON oidc_payloads (expires_at);

CREATE TABLE IF NOT EXISTS identidade_acessos (
    usuario_id     UUID NOT NULL REFERENCES users(id),
    sistema        TEXT NOT NULL DEFAULT 'chamelleon',
    papel          TEXT NOT NULL CHECK (papel IN ('administrador', 'gestor', 'executor', 'consultor')),
    escopos        JSONB NOT NULL DEFAULT '[]'::jsonb,
    status         TEXT NOT NULL CHECK (status IN ('ativo', 'convidado', 'revogado')),
    acesso_versao  INTEGER NOT NULL DEFAULT 1,
    atualizado_em  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    atualizado_por TEXT,
    PRIMARY KEY (usuario_id, sistema)
);

CREATE TABLE IF NOT EXISTS identidade_convites (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    usuario_id   UUID NOT NULL REFERENCES users(id),
    token_hash   TEXT NOT NULL UNIQUE,
    expira_em    TIMESTAMPTZ NOT NULL,
    usado_em     TIMESTAMPTZ,
    criado_em    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_identidade_convites_usuario ON identidade_convites (usuario_id);

CREATE TABLE IF NOT EXISTS identidade_otp (
    usuario_id     UUID PRIMARY KEY REFERENCES users(id),
    codigo_hash    TEXT NOT NULL,
    expira_em      TIMESTAMPTZ NOT NULL,
    tentativas     INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate  TIMESTAMPTZ,
    atualizado_em  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS identidade_auditoria (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ocorrido_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ip          TEXT,
    email       TEXT,
    evento      TEXT NOT NULL,
    resultado   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_identidade_auditoria_quando ON identidade_auditoria (ocorrido_em DESC);

CREATE TABLE IF NOT EXISTS identidade_limites (
    chave        TEXT NOT NULL,
    janela_ini   TIMESTAMPTZ NOT NULL,
    contagem     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chave, janela_ini)
);

CREATE TABLE IF NOT EXISTS identidade_outbox (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    usuario_id        UUID REFERENCES users(id),
    event_type        TEXT NOT NULL,
    payload_json      JSONB NOT NULL DEFAULT '{}'::jsonb,
    idempotency_key   TEXT NOT NULL UNIQUE,
    status            TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'delivered', 'failed', 'recusado')),
    attempts          INTEGER NOT NULL DEFAULT 0,
    next_retry_at     TIMESTAMPTZ,
    last_error        TEXT,
    http_status       INTEGER,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    delivered_at      TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_identidade_outbox_fila
    ON identidade_outbox (status, next_retry_at, created_at);
CREATE INDEX IF NOT EXISTS idx_identidade_outbox_usuario
    ON identidade_outbox (usuario_id, created_at DESC);

INSERT INTO app_registry (app_id, name, webhook_url, webhook_secret, return_origins, active)
VALUES (
    'chamelleon',
    'Chamelleon',
    'https://chamelleon.com.br/api/s2s/hub/identidade',
    NULL,
    ARRAY['https://chamelleon.com.br']::TEXT[],
    TRUE
)
ON CONFLICT (app_id) DO NOTHING;
