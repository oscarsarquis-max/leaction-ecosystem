-- 182: Curso Aberto — programa próprio no lugar da BNCC/ENEM.
BEGIN;

ALTER TABLE public.inove_disciplinas
  ADD COLUMN IF NOT EXISTS tipo_curriculo VARCHAR(16) NOT NULL DEFAULT 'oficial',
  ADD COLUMN IF NOT EXISTS publico VARCHAR(64),
  ADD COLUMN IF NOT EXISTS programa JSONB;

ALTER TABLE public.inove_disciplinas DROP CONSTRAINT IF EXISTS ck_inove_disc_tipo_curriculo;
ALTER TABLE public.inove_disciplinas
  ADD CONSTRAINT ck_inove_disc_tipo_curriculo
  CHECK (tipo_curriculo IN ('oficial', 'aberto'));

ALTER TABLE public.inove_roteiro_conteudo_cache DROP CONSTRAINT IF EXISTS ck_inove_roteiro_conteudo_fonte;
ALTER TABLE public.inove_roteiro_conteudo_cache
  ADD CONSTRAINT ck_inove_roteiro_conteudo_fonte
  CHECK (fonte IN ('bncc', 'ementa', 'enem', 'programa'));

COMMIT;
