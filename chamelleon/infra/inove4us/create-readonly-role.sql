-- Papel somente leitura para o Chamelleon ler o inove4us.
-- Rode no psql, conectado ao banco inove4us, com um usuário que possa criar papéis.
-- A senha é digitada na hora e não fica neste arquivo:
--   psql "host=... dbname=inove4us user=... sslmode=require" -v ON_ERROR_STOP=1 -f infra/inove4us/create-readonly-role.sql

\prompt 'Senha do papel chamelleon_ro: ' ro_password

CREATE ROLE chamelleon_ro LOGIN PASSWORD :'ro_password';

GRANT CONNECT ON DATABASE inove4us TO chamelleon_ro;
GRANT USAGE ON SCHEMA public TO chamelleon_ro;

-- Caminho da instituição até a turma:
-- ctdi_clie.instituicao_b2b_id → inove_instituicoes.id_clie
-- → inove_periodos_letivos → inove_cursos → inove_turmas
-- Períodos e instituições entram porque o curso não guarda a instituição direto.
GRANT SELECT ON TABLE
    public.inove_agenda_eventos,
    public.inove_aulas_simples,
    public.inove_turmas,
    public.inove_cursos,
    public.inove_disciplinas,
    public.inove_periodos_letivos,
    public.inove_instituicoes,
    public.ctdi_clie
TO chamelleon_ro;

ALTER ROLE chamelleon_ro SET default_transaction_read_only = on;
ALTER ROLE chamelleon_ro SET statement_timeout = '15s';

SET ROLE chamelleon_ro;

SELECT 'inove_agenda_eventos' AS tabela, count(*) FROM public.inove_agenda_eventos;
SELECT 'inove_aulas_simples' AS tabela, count(*) FROM public.inove_aulas_simples;
SELECT 'inove_turmas' AS tabela, count(*) FROM public.inove_turmas;
SELECT 'inove_cursos' AS tabela, count(*) FROM public.inove_cursos;
SELECT 'inove_disciplinas' AS tabela, count(*) FROM public.inove_disciplinas;
SELECT 'inove_periodos_letivos' AS tabela, count(*) FROM public.inove_periodos_letivos;
SELECT 'inove_instituicoes' AS tabela, count(*) FROM public.inove_instituicoes;
SELECT 'ctdi_clie' AS tabela, count(*) FROM public.ctdi_clie;

DO $$
BEGIN
  BEGIN
    INSERT INTO public.inove_turmas (curso_id, nome)
    VALUES (0, 'chamelleon-ro-nao-deve-gravar');
    RAISE EXCEPTION 'chamelleon_ro conseguiu inserir; revogue o papel';
  EXCEPTION
    WHEN SQLSTATE '25006' OR SQLSTATE '42501' THEN
      RAISE NOTICE 'INSERT recusado como esperado (%): %', SQLSTATE, SQLERRM;
  END;
END $$;

RESET ROLE;
