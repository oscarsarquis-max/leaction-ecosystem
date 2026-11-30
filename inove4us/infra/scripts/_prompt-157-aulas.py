#!/usr/bin/env python3
"""157 — inventário de tabelas aula/agenda/plano (só leitura)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3
from _ecs_repor_credito import run_python, service_network

CODE = r"""
import json
from psycopg2.extras import RealDictCursor
from db import get_conn
out={}
with get_conn() as conn:
 with conn.cursor(cursor_factory=RealDictCursor) as c:
  c.execute("""
   SELECT table_name FROM information_schema.tables
    WHERE table_schema='public' AND (
      table_name ILIKE '%%aula%%' OR table_name ILIKE '%%agenda%%' OR table_name ILIKE '%%plano%%'
    ) ORDER BY 1""")
  out['tables']=[r['table_name'] for r in c.fetchall()]
  cols={}
  for t in out['tables']:
   c.execute('SELECT column_name FROM information_schema.columns WHERE table_name=%s ORDER BY 1',(t,))
   cols[t]=[r['column_name'] for r in c.fetchall()]
  out['cols']=cols
  counts={}
  for t,cs in cols.items():
   if 'id_clie' not in cs: continue
   if not any(x in t for x in ('aula','plano','agenda')): continue
   c.execute(f'SELECT id_clie, COUNT(*)::int n FROM {t} WHERE id_clie = ANY(%s) GROUP BY 1 ORDER BY 1',([4,15,17,20,21,999],))
   counts[t]=[dict(r) for r in c.fetchall()]
  out['counts_by_table']=counts
print(json.dumps(out,ensure_ascii=False,default=str))
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
