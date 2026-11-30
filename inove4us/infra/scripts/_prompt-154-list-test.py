#!/usr/bin/env python3
"""154 — lista ctdi_clie candidatos a is_test (só leitura)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3
from _ecs_repor_credito import run_python, service_network

CODE = r"""
import json,re
from psycopg2.extras import RealDictCursor
from db import get_conn
TR=re.compile(r'(leaction\.com\.br|homolog|teste|test@|example\.com|localhost|varredura|@inove\.test)',re.I)
def mask(e):
 e=(e or '').strip().lower()
 if not e or '@' not in e: return e or None
 u,d=e.split('@',1); return (u[:2]+'***@'+d) if u else ('***@'+d)
out={'prompt':154}
with get_conn() as conn:
 with conn.cursor(cursor_factory=RealDictCursor) as c:
  c.execute('SELECT id_clie, mail_clie, COALESCE(is_test,false) AS is_test, plan_tier FROM ctdi_clie ORDER BY id_clie')
  rows=[dict(r) for r in c.fetchall()]
candidatos=[]; leaction=[]; homologador=None
for r in rows:
 mail=(r.get('mail_clie') or '').strip().lower()
 already=bool(r.get('is_test'))
 regex=bool(TR.search(mail))
 item={'id_clie':int(r['id_clie']),'mail_masked':mask(mail),'mail':mail,'is_test':already,'regex':regex,'plan_tier':r.get('plan_tier')}
 if mail=='homologador@leaction.com.br':
  homologador=item; continue
 if mail.endswith('@leaction.com.br'):
  leaction.append(item); continue
 if already or regex:
  item['criterio']=('is_test' if already else '')+(('+regex' if already and regex else '') if already else ('regex' if regex else ''))
  if already and not regex: item['criterio']='is_test'
  elif already and regex: item['criterio']='is_test+regex'
  elif regex: item['criterio']='regex'
  candidatos.append(item)
out['marcar']=candidatos
out['leaction_aparte']=leaction
out['homologador']=homologador
out['total_contas']=len(rows)
print(json.dumps(out,ensure_ascii=False))
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
