-- 187b — validade da assinatura mensal.
-- Aditiva. NULL = sem vencimento (contratos avulsos já existentes).

BEGIN;

ALTER TABLE public.school_instituicoes
    ADD COLUMN IF NOT EXISTS plano_valido_ate DATE;

COMMENT ON COLUMN public.school_instituicoes.plano_valido_ate IS
  'Último dia pago da assinatura mensal. NULL não vence. Após esta data mais 3 dias, a escola volta a gratuita.';

COMMIT;
