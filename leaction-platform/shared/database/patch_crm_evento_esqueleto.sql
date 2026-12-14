-- Esqueleto do evento, fila de não mapeados e contagem de duplicados (prompt 155).
-- Aditivo e idempotente. id continua SERIAL.
-- criado_em segue sendo o recebimento. occurred_at_utc é o instante do fato.
--
-- Aplicar antes de recarregar o gateway:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f shared/database/patch_crm_evento_esqueleto.sql

ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS event_uuid UUID NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(200) NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS event_version SMALLINT NOT NULL DEFAULT 1;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS occurred_at_utc TIMESTAMPTZ NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS environment VARCHAR(16) NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS event_origin VARCHAR(24) NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS schema_valid BOOLEAN NULL;
ALTER TABLE crm_eventos
    ADD COLUMN IF NOT EXISTS ingestion_error TEXT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_crm_eventos_event_uuid
    ON crm_eventos (event_uuid)
    WHERE event_uuid IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_crm_eventos_idempotency_key
    ON crm_eventos (idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_crm_eventos_occurred_at
    ON crm_eventos (occurred_at_utc DESC);

-- Postgres 17.9 não aceita ADD CONSTRAINT IF NOT EXISTS.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'chk_crm_eventos_event_origin'
  ) THEN
    ALTER TABLE crm_eventos
      ADD CONSTRAINT chk_crm_eventos_event_origin
      CHECK (
        event_origin IS NULL
        OR event_origin IN ('navegador', 'servidor', 'webhook', 'importacao', 'manual', 'api')
      );
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS crm_eventos_nao_mapeados (
    sistema_origem TEXT NOT NULL,
    tipo_evento TEXT NOT NULL,
    rota TEXT NULL,
    qtd BIGINT NOT NULL DEFAULT 0,
    primeira_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ultima_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    responsavel VARCHAR(160) NULL,
    resolvido BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (sistema_origem, tipo_evento)
);

-- Sem esta tabela o endpoint de qualidade não tem como contar o que foi barrado,
-- porque o duplicado não vira linha em crm_eventos.
CREATE TABLE IF NOT EXISTS crm_eventos_duplicados (
    id BIGSERIAL PRIMARY KEY,
    event_uuid UUID NULL,
    idempotency_key VARCHAR(200) NULL,
    id_evento_original INTEGER NULL,
    barrado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_crm_eventos_duplicados_barrado
    ON crm_eventos_duplicados (barrado_em DESC);

COMMENT ON COLUMN crm_eventos.occurred_at_utc IS
  'Instante do fato. Nulo até a ingestão copiar criado_em quando o cliente não enviou.';
COMMENT ON COLUMN crm_eventos.event_origin IS
  'navegador, servidor, webhook, importacao, manual, api. Ausente na ingestão vira navegador.';
