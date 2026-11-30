-- 154: marcações teste/homologação do Sponge (aditiva, reversível).
BEGIN;

CREATE TABLE IF NOT EXISTS public.crm_marcacoes (
  id BIGSERIAL PRIMARY KEY,
  sistema_origem TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('instituicao', 'usuario')),
  ref TEXT NOT NULL,
  categoria TEXT NOT NULL CHECK (categoria IN ('teste', 'homologacao')),
  motivo TEXT NULL,
  criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (sistema_origem, tipo, ref)
);

CREATE INDEX IF NOT EXISTS idx_crm_marcacoes_tipo_ref
  ON public.crm_marcacoes (tipo, ref);

CREATE INDEX IF NOT EXISTS idx_crm_marcacoes_categoria
  ON public.crm_marcacoes (categoria);

COMMIT;
