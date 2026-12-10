# Leitura do inove4us pelo Chamelleon

O Chamelleon lê turmas, aulas da semana e ocorrências. Não grava no banco do inove4us.

## O que o papel `chamelleon_ro` pode

- Entrar no banco `inove4us`.
- `SELECT` em `inove_agenda_eventos`, `inove_aulas_simples`, `inove_turmas`, `inove_cursos`, `inove_disciplinas`, `inove_periodos_letivos`, `inove_instituicoes` e `ctdi_clie`.
- Sessão somente leitura e tempo máximo de 15 segundos por comando.

Não pode `INSERT`, `UPDATE`, `DELETE` nem ver as outras tabelas.

O curso não aponta direto para a instituição. O caminho é `ctdi_clie.instituicao_b2b_id` → `inove_instituicoes` (pelo `id_clie`) → `inove_periodos_letivos` → `inove_cursos` → `inove_turmas`. Por isso períodos e instituições também entram no `SELECT`.

## Como criar

No `psql`, conectado ao banco `inove4us` com um usuário administrador. A senha é pedida na hora e não vai para o arquivo:

```text
psql "host=<endpoint> dbname=inove4us user=<admin> sslmode=require" -v ON_ERROR_STOP=1 -f infra/inove4us/create-readonly-role.sql
```

Se o papel já existir, não rode o `CREATE ROLE` de novo. No `psql`, depois do `\prompt`:

```text
ALTER ROLE chamelleon_ro PASSWORD :'ro_password';
```

## Como revogar

```text
REVOKE ALL ON TABLE
    public.inove_agenda_eventos,
    public.inove_aulas_simples,
    public.inove_turmas,
    public.inove_cursos,
    public.inove_disciplinas,
    public.inove_periodos_letivos,
    public.inove_instituicoes,
    public.ctdi_clie
FROM chamelleon_ro;
REVOKE USAGE ON SCHEMA public FROM chamelleon_ro;
REVOKE CONNECT ON DATABASE inove4us FROM chamelleon_ro;
DROP ROLE chamelleon_ro;
```

## Variável no Chamelleon

Formato, sem valores reais:

```text
INOVE4US_DATABASE_URL=postgresql://chamelleon_ro:<senha>@<host>:5432/inove4us?sslmode=require
```

O host é o endpoint privado do RDS. A sincronização em produção só liga o timer de 30 minutos quando essa variável existe.
