BEGIN;

ALTER TABLE public.school_instituicoes
    DROP COLUMN IF EXISTS plano_valido_ate;

COMMIT;
