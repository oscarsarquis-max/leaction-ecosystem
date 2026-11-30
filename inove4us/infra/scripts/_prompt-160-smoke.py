#!/usr/bin/env python3
"""160 — smoke DB: cria feedback ajuda, responde, confere aviso."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boto3
from _ecs_repor_credito import run_python, service_network

CODE = (
    "import json, uuid\n"
    "from psycopg2.extras import RealDictCursor, Json\n"
    "from db import get_conn\n"
    "def mask(e):\n"
    " e=(e or '').strip().lower()\n"
    " if '@' not in e: return e\n"
    " u,d=e.split('@',1); return u[:2]+'***@'+d\n"
    "out={'prompt':160}\n"
    "with get_conn() as conn:\n"
    " with conn.cursor(cursor_factory=RealDictCursor) as c:\n"
    "  c.execute(\"INSERT INTO public.inove_user_feedbacks "
    "(user_email, id_clie, tipo, mensagem, status) VALUES "
    "('oscar@oscarsarquis.com.br', 17, 'ajuda', "
    "'Smoke 160 — preciso de ajuda (cursor)', 'pendente') "
    "RETURNING id, tipo, status, user_email\")\n"
    "  row=dict(c.fetchone()); conn.commit()\n"
    "  out['created']={'id':row['id'],'tipo':row['tipo'],"
    "'status':row['status'],'email':mask(row['user_email'])}\n"
    "  fid=row['id']; retorno='Resposta smoke 160: equipe recebeu seu pedido.'\n"
    "  c.execute('UPDATE public.inove_user_feedbacks SET status=%s, "
    "retorno_texto=%s, retorno_em=CURRENT_TIMESTAMP WHERE id=%s "
    "RETURNING id, status, retorno_texto, id_clie, tipo',"
    "('lido', retorno, fid))\n"
    "  upd=dict(c.fetchone())\n"
    "  c.execute('''CREATE TABLE IF NOT EXISTS public.inove_avisos_mesa ("
    "id UUID PRIMARY KEY, instituicao_b2b_id UUID, texto TEXT NOT NULL, "
    "disciplina_nome TEXT, turma_nome TEXT, disciplina_id UUID, turma_id UUID, "
    "ativo BOOLEAN NOT NULL DEFAULT TRUE, "
    "synced_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)''')\n"
    "  c.execute('ALTER TABLE public.inove_avisos_mesa "
    "ADD COLUMN IF NOT EXISTS professor_b2c_id INTEGER')\n"
    "  c.execute(\"ALTER TABLE public.inove_avisos_mesa "
    "ADD COLUMN IF NOT EXISTS tipo VARCHAR(64) NOT NULL DEFAULT 'geral'\")\n"
    "  c.execute('ALTER TABLE public.inove_avisos_mesa "
    "ADD COLUMN IF NOT EXISTS meta_json JSONB')\n"
    "  aviso_id=str(uuid.uuid4())\n"
    "  meta={'feedback_id':upd['id'],'tipo_feedback':upd['tipo'],"
    "'rotulo':'Resposta ao seu feedback (Nina)','retorno_texto':retorno}\n"
    "  c.execute('INSERT INTO public.inove_avisos_mesa "
    "(id, instituicao_b2b_id, texto, ativo, synced_at, professor_b2c_id, tipo, meta_json) "
    "VALUES (%s::uuid, NULL, %s, TRUE, CURRENT_TIMESTAMP, %s, %s, %s)',"
    "(aviso_id, retorno, int(upd['id_clie']), 'resposta_feedback_nina', Json(meta)))\n"
    "  conn.commit()\n"
    "  c.execute('SELECT id::text, tipo, left(texto,60) AS texto, "
    "professor_b2c_id, ativo FROM inove_avisos_mesa WHERE id=%s::uuid',(aviso_id,))\n"
    "  out['aviso']=dict(c.fetchone())\n"
    "  out['updated']={'id':upd['id'],'status':upd['status'],"
    "'has_retorno':bool(upd.get('retorno_texto'))}\n"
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
