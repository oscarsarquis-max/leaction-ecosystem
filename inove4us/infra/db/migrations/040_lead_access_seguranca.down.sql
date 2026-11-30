-- 152 down: remove colunas de segurança do código de acesso.
BEGIN;

ALTER TABLE public.ctdi_lead_access
  DROP COLUMN IF EXISTS tentativas;

ALTER TABLE public.ctdi_lead_access
  DROP COLUMN IF EXISTS usado_em;

COMMIT;
