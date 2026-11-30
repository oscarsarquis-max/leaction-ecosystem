-- 152: código de acesso — uso único, expiração 15 min, limite de tentativas.
BEGIN;

ALTER TABLE public.ctdi_lead_access
  ADD COLUMN IF NOT EXISTS tentativas INT NOT NULL DEFAULT 0;

ALTER TABLE public.ctdi_lead_access
  ADD COLUMN IF NOT EXISTS usado_em TIMESTAMPTZ;

COMMENT ON COLUMN public.ctdi_lead_access.tentativas IS
  'Tentativas falhas de verificação; bloqueia em >= 5.';
COMMENT ON COLUMN public.ctdi_lead_access.usado_em IS
  'Quando o código foi consumido com sucesso (uso único).';

COMMIT;
