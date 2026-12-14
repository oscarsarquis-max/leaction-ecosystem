-- API de leitura v1 do Muse (prompt 161).
-- Aditivo e idempotente. Não grava segredo. Não reativa app revogado.
-- Não sobrescreve escopo, limite nem credencial se o app já existir.
--
-- app_registry no main: webhook_url e webhook_secret são anuláveis.
-- return_origins, active e created_at têm default. O INSERT não precisa preenchê-los.
--
-- Aplicar antes de recarregar o gateway:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f shared/database/patch_crm_api_leitura.sql

ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_secret_hash TEXT NULL;
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_secret_algo VARCHAR(24) NULL;
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_secret_version TEXT NULL;
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_secret_rotated_at TIMESTAMPTZ NULL;
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_scopes TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS read_rate_per_min INTEGER NOT NULL DEFAULT 60;
ALTER TABLE app_registry
    ADD COLUMN IF NOT EXISTS last_read_at TIMESTAMPTZ NULL;

COMMENT ON COLUMN app_registry.read_secret_hash IS
  'SHA-256 hexadecimal minúsculo do segredo de leitura. Nunca o segredo.';

ALTER TABLE crm_content_pieces
    ADD COLUMN IF NOT EXISTS ambiente VARCHAR(12) NOT NULL DEFAULT 'producao';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'chk_crm_content_pieces_ambiente'
  ) THEN
    ALTER TABLE crm_content_pieces
      ADD CONSTRAINT chk_crm_content_pieces_ambiente
      CHECK (ambiente IN ('producao', 'teste'));
  END IF;
END $$;

UPDATE crm_content_pieces
   SET ambiente = 'teste'
 WHERE content_id = 'p154teste'
   AND ambiente IS DISTINCT FROM 'teste';

CREATE TABLE IF NOT EXISTS crm_api_access_log (
    id BIGSERIAL PRIMARY KEY,
    app_id TEXT NOT NULL,
    rota_template TEXT NOT NULL,
    metodo VARCHAR(8) NOT NULL,
    status INTEGER NOT NULL,
    itens INTEGER NULL,
    ip_hmac VARCHAR(128) NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_crm_api_access_log_app_criado
    ON crm_api_access_log (app_id, criado_em DESC);

COMMENT ON COLUMN crm_api_access_log.rota_template IS
  'Molde da rota, sem query string.';
COMMENT ON COLUMN crm_api_access_log.ip_hmac IS
  'HMAC do IP com segredo do servidor. Não é SHA-256 puro do IP.';

DO $$
DECLARE
  existente app_registry%ROWTYPE;
  escopos TEXT[] := ARRAY['crm:pecas:read','crm:campanhas:read','crm:canais:read','crm:qualidade:read']::TEXT[];
BEGIN
  SELECT * INTO existente FROM app_registry WHERE app_id = 'agente-conteudo';
  IF NOT FOUND THEN
    INSERT INTO app_registry (app_id, name, active, read_scopes, read_rate_per_min)
    VALUES (
      'agente-conteudo',
      'Muse — conteúdo, redes e estratégia',
      TRUE,
      escopos,
      60
    );
    RETURN;
  END IF;
  IF existente.name IS DISTINCT FROM 'Muse — conteúdo, redes e estratégia'
     OR existente.read_scopes IS DISTINCT FROM escopos
     OR existente.read_rate_per_min IS DISTINCT FROM 60
  THEN
    RAISE EXCEPTION
      'agente-conteudo diverge (active=%, scopes=%, rate=%) — migração não altera',
      existente.active, existente.read_scopes, existente.read_rate_per_min;
  END IF;
END $$;
