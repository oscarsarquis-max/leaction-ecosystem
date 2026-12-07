-- 183 — plano da escola (gratuito/pago) e código de acesso do gestor.
-- Aditiva: escolas já existentes ficam com plano 'pago' (default).
-- O código de acesso guarda só o hash.

BEGIN;

ALTER TABLE public.school_instituicoes
    ADD COLUMN IF NOT EXISTS plano VARCHAR(16) NOT NULL DEFAULT 'pago';

ALTER TABLE public.school_instituicoes
    DROP CONSTRAINT IF EXISTS chk_school_instituicoes_plano;

ALTER TABLE public.school_instituicoes
    ADD CONSTRAINT chk_school_instituicoes_plano
        CHECK (plano IN ('gratuito', 'pago'));

ALTER TABLE public.school_instituicoes
    ADD COLUMN IF NOT EXISTS cidade VARCHAR(120);

ALTER TABLE public.school_instituicoes
    ADD COLUMN IF NOT EXISTS uf CHAR(2);

COMMENT ON COLUMN public.school_instituicoes.plano IS
  'gratuito = um gestor, sem IA e sem convite. pago = licenças do Hub.';
COMMENT ON COLUMN public.school_instituicoes.cidade IS
  'Cidade informada na criação da escola gratuita.';
COMMENT ON COLUMN public.school_instituicoes.uf IS
  'UF (2 letras) informada na criação da escola gratuita.';

ALTER TABLE public.school_gestores
    ALTER COLUMN senha_hash DROP NOT NULL;

COMMENT ON COLUMN public.school_gestores.senha_hash IS
  'Obsoleto no acesso por código (183). Permanece nulo para gestores novos.';

CREATE TABLE IF NOT EXISTS public.school_gestor_codigos (
    gestor_id           UUID PRIMARY KEY
        REFERENCES public.school_gestores (id) ON DELETE CASCADE,
    codigo_hash         TEXT NOT NULL,
    criado_em           TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tentativas_erradas  INTEGER NOT NULL DEFAULT 0,
    usado_em            TIMESTAMPTZ
);

COMMENT ON TABLE public.school_gestor_codigos IS
  'Código de acesso do gestor (LA-XXXXXX). Só o hash. 15 min, uso único, 5 erros.';
COMMENT ON COLUMN public.school_gestor_codigos.codigo_hash IS
  'Hash do código. O texto do código não é persistido.';

COMMIT;
