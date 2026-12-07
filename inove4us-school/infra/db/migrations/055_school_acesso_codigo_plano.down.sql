BEGIN;

DROP TABLE IF EXISTS public.school_gestor_codigos;

ALTER TABLE public.school_instituicoes
    DROP CONSTRAINT IF EXISTS chk_school_instituicoes_plano;

ALTER TABLE public.school_instituicoes
    DROP COLUMN IF EXISTS plano;

ALTER TABLE public.school_instituicoes
    DROP COLUMN IF EXISTS cidade;

ALTER TABLE public.school_instituicoes
    DROP COLUMN IF EXISTS uf;

-- Só volta a exigir senha se nenhuma linha ficou sem hash.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.school_gestores WHERE senha_hash IS NULL
    ) THEN
        ALTER TABLE public.school_gestores
            ALTER COLUMN senha_hash SET NOT NULL;
    END IF;
END $$;

COMMIT;
