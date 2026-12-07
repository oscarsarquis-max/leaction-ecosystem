BEGIN;

DELETE FROM public.inove_roteiro_conteudo_cache WHERE fonte = 'programa';

ALTER TABLE public.inove_roteiro_conteudo_cache DROP CONSTRAINT IF EXISTS ck_inove_roteiro_conteudo_fonte;
ALTER TABLE public.inove_roteiro_conteudo_cache
  ADD CONSTRAINT ck_inove_roteiro_conteudo_fonte
  CHECK (fonte IN ('bncc', 'ementa', 'enem'));

ALTER TABLE public.inove_disciplinas DROP CONSTRAINT IF EXISTS ck_inove_disc_tipo_curriculo;
ALTER TABLE public.inove_disciplinas DROP COLUMN IF EXISTS programa;
ALTER TABLE public.inove_disciplinas DROP COLUMN IF EXISTS publico;
ALTER TABLE public.inove_disciplinas DROP COLUMN IF EXISTS tipo_curriculo;

COMMIT;
