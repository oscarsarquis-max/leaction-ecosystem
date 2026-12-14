-- Sponge: origem e qualidade da sessão (prompt 152).
-- Aditivo. Colunas nulas. Não preenche sessão antiga.
-- Nulo continua significando desconhecido.
--
-- Aplicar antes de recarregar o gateway:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f shared/database/patch_crm_origem_sessao.sql

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS utm_source VARCHAR(255) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS utm_medium VARCHAR(255) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS utm_campaign VARCHAR(255) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS utm_content VARCHAR(255) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS utm_term VARCHAR(255) NULL;

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS referrer_url TEXT NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS referrer_dominio VARCHAR(255) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS landing_page TEXT NULL;

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS channel_group VARCHAR(64) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS traffic_quality VARCHAR(32) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS internal_reason VARCHAR(64) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS environment VARCHAR(16) NULL;

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS device_type VARCHAR(32) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS browser VARCHAR(64) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS operating_system VARCHAR(64) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS language VARCHAR(16) NULL;

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS sessao_iniciada_em TIMESTAMPTZ NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS sessao_encerrada_em TIMESTAMPTZ NULL;

COMMENT ON COLUMN crm_sessoes.traffic_quality IS
  'real, interno, teste, robo_provavel, monitoramento, muse, desconhecido. Nulo = desconhecido.';
COMMENT ON COLUMN crm_sessoes.internal_reason IS
  'usuario_interno, ip_marcado, conta_teste, parametro_qa, user_agent, manual.';
COMMENT ON COLUMN crm_sessoes.environment IS
  'producao, homologacao, desenvolvimento, teste.';
COMMENT ON COLUMN crm_sessoes.channel_group IS
  'Grupo derivado na ingestão. A primeira origem da sessão não é sobrescrita.';

CREATE INDEX IF NOT EXISTS idx_crm_sessoes_traffic_quality
    ON crm_sessoes (traffic_quality);

CREATE INDEX IF NOT EXISTS idx_crm_sessoes_utm_source_campaign
    ON crm_sessoes (utm_source, utm_campaign);

CREATE INDEX IF NOT EXISTS idx_crm_sessoes_channel_criado
    ON crm_sessoes (channel_group, criado_em DESC);
