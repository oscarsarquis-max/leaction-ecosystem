-- Sponge: peças, campanhas e links rastreados (prompt 154).
-- Aditivo e idempotente. Não altera funil nem taxonomia.
-- O clique em /r/:slug grava o evento antes de existir sessão do visitante,
-- então crm_eventos.id_sessao passa a aceitar nulo. O evento não leva IP,
-- user agent nem a query do destino.
--
-- Aplicar antes de recarregar o gateway:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f shared/database/patch_crm_conteudo.sql

CREATE TABLE IF NOT EXISTS crm_content_pieces (
    content_id VARCHAR(32) PRIMARY KEY,
    sistema VARCHAR(64) NULL,
    conta VARCHAR(64) NULL,
    canal VARCHAR(32) NULL,
    formato VARCHAR(32) NULL,
    titulo TEXT NULL,
    gancho TEXT NULL,
    tema VARCHAR(64) NULL,
    publico VARCHAR(64) NULL,
    hipotese TEXT NULL,
    cta TEXT NULL,
    destino_url TEXT NULL,
    organico_ou_pago VARCHAR(16) NULL,
    parceiro VARCHAR(160) NULL,
    publicado_em TIMESTAMPTZ NULL,
    url_publica TEXT NULL,
    id_plataforma VARCHAR(128) NULL,
    estado VARCHAR(24) NOT NULL DEFAULT 'rascunho',
    na_bio BOOLEAN NOT NULL DEFAULT FALSE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE crm_content_pieces ADD COLUMN IF NOT EXISTS na_bio BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS crm_campaigns (
    campaign_id VARCHAR(64) PRIMARY KEY,
    nome TEXT NOT NULL,
    objetivo TEXT NULL,
    canal VARCHAR(32) NULL,
    inicio_em TIMESTAMPTZ NULL,
    fim_em TIMESTAMPTZ NULL,
    verba_centavos BIGINT NULL,
    gasto_centavos BIGINT NULL,
    moeda VARCHAR(3) NOT NULL DEFAULT 'BRL',
    estado VARCHAR(24) NOT NULL DEFAULT 'rascunho',
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crm_tracking_links (
    slug VARCHAR(32) PRIMARY KEY,
    destino_url TEXT NOT NULL,
    content_id VARCHAR(32) NULL REFERENCES crm_content_pieces (content_id),
    campaign_id VARCHAR(64) NULL REFERENCES crm_campaigns (campaign_id),
    utm_source VARCHAR(255) NULL,
    utm_medium VARCHAR(255) NULL,
    utm_campaign VARCHAR(255) NULL,
    utm_content VARCHAR(255) NULL,
    utm_term VARCHAR(255) NULL,
    cliques INTEGER NOT NULL DEFAULT 0,
    primeiro_clique_em TIMESTAMPTZ NULL,
    ultimo_clique_em TIMESTAMPTZ NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS content_id VARCHAR(32) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS campaign_id VARCHAR(64) NULL;
ALTER TABLE crm_sessoes
    ADD COLUMN IF NOT EXISTS tracking_link_slug VARCHAR(32) NULL;

CREATE INDEX IF NOT EXISTS idx_crm_sessoes_content_id
    ON crm_sessoes (content_id);

CREATE INDEX IF NOT EXISTS idx_crm_sessoes_campaign_id
    ON crm_sessoes (campaign_id);

ALTER TABLE crm_eventos
    ALTER COLUMN id_sessao DROP NOT NULL;

COMMENT ON COLUMN crm_sessoes.content_id IS
  'Peça da primeira atribuição. Não é sobrescrita. Nulo = sem peça.';
COMMENT ON COLUMN crm_sessoes.campaign_id IS
  'Campanha da primeira atribuição. Não é sobrescrita.';
COMMENT ON COLUMN crm_sessoes.tracking_link_slug IS
  'Slug do link rastreado da primeira atribuição. Não é sobrescrito.';

-- Só o clique do redirecionador existe antes da sessão.
-- Qualquer outro evento sem id_sessao é erro e não pode sumir dos funis em silêncio.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'chk_crm_eventos_sessao_nula'
  ) THEN
    ALTER TABLE crm_eventos
      ADD CONSTRAINT chk_crm_eventos_sessao_nula
      CHECK (id_sessao IS NOT NULL OR tipo_evento = 'link_clicado');
  END IF;
END $$;
