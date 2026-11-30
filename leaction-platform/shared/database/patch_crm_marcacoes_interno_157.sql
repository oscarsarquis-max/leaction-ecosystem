-- 157: categoria 'interno' em crm_marcacoes (aditiva, reversível)
BEGIN;

ALTER TABLE public.crm_marcacoes
  DROP CONSTRAINT IF EXISTS crm_marcacoes_categoria_check;

ALTER TABLE public.crm_marcacoes
  ADD CONSTRAINT crm_marcacoes_categoria_check
  CHECK (categoria IN ('teste', 'homologacao', 'interno'));

COMMIT;
