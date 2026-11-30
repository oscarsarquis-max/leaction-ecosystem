#!/usr/bin/env python3
"""157 — contagens desafios/aulas/agenda + desafios 15/09."""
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

IDS=[4,15,17,20,21,999]

def mask(e):
 e=(e or '').strip().lower()
 if not e or '@' not in e: return e
 u,d=e.split('@',1); return (u[:2]+'***@'+d) if u else ('***@'+d)

def cols(cur, table):
 cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name=%s",(table,))
 return [r['column_name'] for r in cur.fetchall()]

out={'prompt':157}
with get_conn() as conn:
 with conn.cursor(cursor_factory=RealDictCursor) as c:
  for t in ['inove_desafios','inove_aulas','inove_aula','aulas_planejamento','agenda','inove_agenda','agenda_eventos','eventos_agenda']:
   c.execute("SELECT to_regclass('public.'||%s) IS NOT NULL AS ok",(t,))
   out.setdefault('tables',{})[t]=bool(c.fetchone()['ok'])
  dc=cols(c,'inove_desafios')
  out['inove_desafios_cols']=dc
  # pick owner col
  owner=None
  for cand in ['id_clie','professor_id','id_professor','cliente_id','owner_id','criado_por']:
   if cand in dc: owner=cand; break
  out['desafio_owner_col']=owner
  datecol=None
  for cand in ['criado_em','created_at','dt_criacao','data_criacao']:
   if cand in dc: datecol=cand; break
  out['desafio_date_col']=datecol
  rows=[]
  for cid in IDS:
   item={'id_clie':cid}
   if owner:
    c.execute(f'SELECT COUNT(*)::int AS n FROM inove_desafios WHERE {owner}=%s',(cid,))
    item['desafios']=c.fetchone()['n']
   # aulas
   for at,acands in [('inove_aulas',['id_clie','professor_id','id_professor']),('inove_aula',['id_clie','professor_id'])]:
    c.execute("SELECT to_regclass('public.'||%s) IS NOT NULL AS ok",(at,))
    if not c.fetchone()['ok']:
     continue
    ac=cols(c,at)
    oc=next((x for x in acands if x in ac),None)
    if oc:
     c.execute(f'SELECT COUNT(*)::int AS n FROM {at} WHERE {oc}=%s',(cid,))
     item['aulas']=c.fetchone()['n']; item['aulas_table']=at; break
   if 'aulas' not in item: item['aulas']=None
   # agenda tables
   item['agenda']=None
   for ag in ['inove_agenda_eventos','agenda_eventos','inove_agenda','agenda_itens']:
    c.execute("SELECT to_regclass('public.'||%s) IS NOT NULL AS ok",(ag,))
    if not c.fetchone()['ok']:
     continue
    agc=cols(c,ag)
    oc=next((x for x in ['id_clie','professor_id','id_professor','cliente_id'] if x in agc),None)
    if oc:
     c.execute(f'SELECT COUNT(*)::int AS n FROM {ag} WHERE {oc}=%s',(cid,))
     item['agenda']=c.fetchone()['n']; item['agenda_table']=ag; break
   rows.append(item)
  out['counts']=rows
  # desafios 15/09
  if owner and datecol:
   c.execute(f'''
    SELECT d.id, d.{owner} AS id_clie, c.mail_clie, d.{datecol}::date AS dia
      FROM inove_desafios d
      LEFT JOIN ctdi_clie c ON c.id_clie = d.{owner}
     WHERE d.{datecol}::date IN (DATE '2025-09-15', DATE '2024-09-15', DATE '2026-09-15')
     ORDER BY d.{datecol}, d.id
   ''')
   drows=[]
   for r in c.fetchall():
    rr=dict(r); rr['mail_masked']=mask(rr.pop('mail_clie',None)); drows.append(rr)
   out['desafios_por_data']=drows
   # also top desafios for 20 and 21
   c.execute(f'''
    SELECT d.{owner} AS id_clie, COUNT(*)::int AS n, MIN(d.{datecol}) AS first, MAX(d.{datecol}) AS last
      FROM inove_desafios d
     WHERE d.{owner} IN (20,21,17,4,15,999)
     GROUP BY 1 ORDER BY 1
   ''')
   out['desafios_por_conta']=[dict(r) for r in c.fetchall()]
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
