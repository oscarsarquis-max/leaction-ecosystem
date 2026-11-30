#!/usr/bin/env python3
"""152 — aplica migration 040 (aditiva) via ECS RunTask. Só ALTER ADD COLUMN."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3

from _ecs_repor_credito import run_python, service_network

SQL = (Path(__file__).resolve().parents[1] / "db" / "migrations" / "040_lead_access_seguranca.sql").read_text(
    encoding="utf-8"
)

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
SELECT column_name FROM information_schema.columns
 WHERE table_schema='public' AND table_name='ctdi_lead_access'
   AND column_name IN ('tentativas','usado_em')
 ORDER BY 1
''')
print('cols', [r[0] for r in cur.fetchall()])
conn.close()
print('MIGRATION_040_OK')
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
