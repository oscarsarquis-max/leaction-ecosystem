#!/usr/bin/env python3
"""160 — confere colunas retorno_* e aplica 005 se faltar."""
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
    "out={'prompt':160}\n"
    "with get_conn() as conn:\n"
    " with conn.cursor(cursor_factory=RealDictCursor) as c:\n"
    "  c.execute(\"SELECT column_name FROM information_schema.columns "
    "WHERE table_schema='public' AND table_name='inove_user_feedbacks' ORDER BY 1\")\n"
    "  cols=[r['column_name'] for r in c.fetchall()]\n"
    "  out['cols']=cols\n"
    "  need=not ('retorno_texto' in cols and 'retorno_em' in cols)\n"
    "  out['needs_005']=need\n"
    "  if need:\n"
    "   c.execute('ALTER TABLE public.inove_user_feedbacks "
    "ADD COLUMN IF NOT EXISTS retorno_texto TEXT')\n"
    "   c.execute('ALTER TABLE public.inove_user_feedbacks "
    "ADD COLUMN IF NOT EXISTS retorno_em TIMESTAMP WITHOUT TIME ZONE')\n"
    "   conn.commit()\n"
    "   out['applied_005']=True\n"
    "  c.execute(\"SELECT column_name FROM information_schema.columns "
    "WHERE table_schema='public' AND table_name='inove_user_feedbacks' "
    "AND column_name IN ('retorno_texto','retorno_em') ORDER BY 1\")\n"
    "  out['retorno_cols']=[r['column_name'] for r in c.fetchall()]\n"
    "print(json.dumps(out,ensure_ascii=False))\n"
)


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
