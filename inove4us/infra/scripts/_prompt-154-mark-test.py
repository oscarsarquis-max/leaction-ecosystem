#!/usr/bin/env python3
"""154 — marca is_test=true nas contas candidatas (reversível)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3
from _ecs_repor_credito import run_python, service_network

IDS = [13, 14, 16]

CODE = f"""
import json
from psycopg2.extras import RealDictCursor
from db import get_conn
ids={IDS!r}
def mask(e):
 e=(e or '').strip().lower()
 if not e or '@' not in e: return e
 u,d=e.split('@',1); return (u[:2]+'***@'+d) if u else ('***@'+d)
with get_conn() as conn:
 with conn.cursor(cursor_factory=RealDictCursor) as c:
  c.execute('SELECT id_clie, mail_clie, COALESCE(is_test,false) AS is_test FROM ctdi_clie WHERE id_clie = ANY(%s) ORDER BY 1',(ids,))
  before=[dict(r) for r in c.fetchall()]
  c.execute('UPDATE ctdi_clie SET is_test=true WHERE id_clie = ANY(%s) RETURNING id_clie, mail_clie, is_test',(ids,))
  after=[dict(r) for r in c.fetchall()]
 conn.commit()
for r in before: r['mail_clie']=mask(r.get('mail_clie'))
for r in after: r['mail_clie']=mask(r.get('mail_clie'))
print(json.dumps({{'before':before,'after':after}},ensure_ascii=False))
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
