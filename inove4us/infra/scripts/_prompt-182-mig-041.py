#!/usr/bin/env python3
"""182 — aplica migration 041 (Curso Aberto) via ECS RunTask, antes do código novo."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _ecs_repor_credito import run_python, service_network
import boto3

SQL = (
    Path(__file__).resolve().parents[1] / "db" / "migrations" / "041_inove_disciplinas_curso_aberto.sql"
).read_text(encoding="utf-8")

CODE = f"""
import os, psycopg2
sql = {SQL!r}
conn = psycopg2.connect(
    host=os.environ['DB_HOST'], port=int(os.environ.get('DB_PORT') or 5432),
    dbname=os.environ['DB_NAME'], user=os.environ['DB_USER'],
    password=os.environ['DB_PASS'], sslmode=os.environ.get('DB_SSLMODE') or 'require',
)
conn.autocommit = True
cur = conn.cursor()
cur.execute(sql)
cur.execute('''
SELECT count(*) FROM public.inove_disciplinas WHERE tipo_curriculo <> 'oficial'
''')
print('nao_oficial', cur.fetchone()[0])
cur.execute('''
SELECT conname FROM pg_constraint
 WHERE conname IN ('ck_inove_disc_tipo_curriculo', 'ck_inove_roteiro_conteudo_fonte')
 ORDER BY 1
''')
print('checks', [r[0] for r in cur.fetchall()])
conn.close()
print('MIGRATION_041_OK')
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
