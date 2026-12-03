#!/usr/bin/env bash
# Contagens do banco `gestao`: todas as tabelas públicas e os números da boulangerie e da demo.
# Roda no host da Lightsail. Só leitura. A coluna `plano` só entra depois da migração 0015.
set -euo pipefail

docker exec -i infra-db-1 psql -U lojadepaes -d gestao -v ON_ERROR_STOP=1 -P pager=off <<'SQL'
SELECT t.table_name AS tabela,
       (xpath('/row/c/text()', query_to_xml(
          format('SELECT count(*) AS c FROM %I.%I', t.table_schema, t.table_name),
          false, true, '')))[1]::text::int AS linhas
  FROM information_schema.tables t
 WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
 ORDER BY 1;

SELECT o.nome_curto,
       (SELECT count(*) FROM ingredientes i WHERE i.organizacao_id = o.id) AS ingredientes,
       (SELECT count(*) FROM lotes l WHERE l.organizacao_id = o.id) AS lotes,
       (SELECT count(*) FROM entradas e WHERE e.organizacao_id = o.id) AS entradas,
       (SELECT count(*) FROM produtos p WHERE p.organizacao_id = o.id) AS produtos,
       (SELECT count(*) FROM receitas r WHERE r.organizacao_id = o.id) AS receitas,
       (SELECT count(*) FROM ordens_producao op WHERE op.organizacao_id = o.id) AS ordens
  FROM organizacoes o
 WHERE o.nome_curto IN ('boulangerie', 'demo')
 ORDER BY 1;

SELECT version_num FROM alembic_version;
SQL

TEM_PLANO="$(docker exec -i infra-db-1 psql -U lojadepaes -d gestao -At -c \
  "SELECT 1 FROM information_schema.columns WHERE table_name='organizacoes' AND column_name='plano'")"
if [ "$TEM_PLANO" = "1" ]; then
  docker exec -i infra-db-1 psql -U lojadepaes -d gestao -P pager=off -c \
    "SELECT nome_curto, plano FROM organizacoes WHERE nome_curto IN ('boulangerie','demo') ORDER BY 1;"
fi
