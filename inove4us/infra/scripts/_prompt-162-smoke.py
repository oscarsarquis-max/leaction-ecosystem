#!/usr/bin/env python3
"""162 — smoke: avisos-mesa SQL for Oscar (id_clie=17) includes feedback 6 devolutiva."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3
from _ecs_repor_credito import run_python, service_network

CODE = (
    "import json\n"
    "from psycopg2.extras import RealDictCursor\n"
    "from db import get_conn\n"
    "out={'prompt':162,'id_clie':17}\n"
    "with get_conn() as conn:\n"
    " with conn.cursor(cursor_factory=RealDictCursor) as c:\n"
    "  c.execute('SELECT id_clie, instituicao_b2b_id::text AS inst "
    "FROM public.ctdi_clie WHERE id_clie=%s',(17,))\n"
    "  clie=dict(c.fetchone() or {})\n"
    "  out['clie']=clie\n"
    "  inst=clie.get('inst')\n"
    "  if inst:\n"
    "   c.execute('''SELECT id::text, tipo, professor_b2c_id, "
    "instituicao_b2b_id::text AS inst, left(texto,80) AS texto, "
    "meta_json->>'feedback_id' AS feedback_id, synced_at::text "
    "FROM public.inove_avisos_mesa WHERE ativo=TRUE AND ("
    "(instituicao_b2b_id IS NOT NULL AND instituicao_b2b_id=%s::uuid "
    "AND (professor_b2c_id IS NULL OR professor_b2c_id=%s)) "
    "OR (professor_b2c_id=%s AND tipo=%s)) "
    "ORDER BY synced_at DESC LIMIT 30''',(inst,17,17,'resposta_feedback_nina'))\n"
    "  else:\n"
    "   c.execute('''SELECT id::text, tipo, professor_b2c_id, "
    "instituicao_b2b_id::text AS inst, left(texto,80) AS texto, "
    "meta_json->>'feedback_id' AS feedback_id, synced_at::text "
    "FROM public.inove_avisos_mesa WHERE ativo=TRUE "
    "AND professor_b2c_id=%s AND tipo=%s "
    "ORDER BY synced_at DESC LIMIT 30''',(17,'resposta_feedback_nina'))\n"
    "  rows=[dict(r) for r in c.fetchall()]\n"
    "  out['avisos']=rows\n"
    "  out['nina']=[r for r in rows if r.get('tipo')=='resposta_feedback_nina']\n"
    "  out['has_feedback_6']=any(str(r.get('feedback_id') or '')=='6' for r in out['nina'])\n"
    "  # isolamento: comunicados de outra escola nao devem aparecer\n"
    "  if inst:\n"
    "   alien=[r for r in rows if r.get('tipo')!='resposta_feedback_nina' "
    "and r.get('inst') and r.get('inst')!=inst]\n"
    "   out['alien_school']=alien\n"
    "  else:\n"
    "   out['alien_school']=[]\n"
    "print(json.dumps(out,ensure_ascii=False,default=str))\n"
)


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
