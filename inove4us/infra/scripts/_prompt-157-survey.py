#!/usr/bin/env python3
"""157 — levantamento + mark is_test (4,15,20,999)."""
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

IDS = [4, 15, 17, 20, 21, 999]

def mask(e):
    e = (e or '').strip().lower()
    if not e or '@' not in e:
        return e
    u, d = e.split('@', 1)
    return (u[:2] + '***@' + d) if u else ('***@' + d)

out = {'prompt': 157}
with get_conn() as conn:
    with conn.cursor(cursor_factory=RealDictCursor) as c:
        c.execute(
            '''
            SELECT id_clie, mail_clie, COALESCE(is_test,false) AS is_test, plan_tier
              FROM ctdi_clie
             WHERE id_clie = ANY(%s)
             ORDER BY id_clie
            ''',
            (IDS,),
        )
        contas = [dict(r) for r in c.fetchall()]

        # desafios / aulas / agenda — nomes de tabela flexíveis
        for row in contas:
            cid = int(row['id_clie'])
            # desafios
            try:
                c.execute(
                    '''
                    SELECT COUNT(*)::int AS n
                      FROM desafio
                     WHERE id_clie = %s OR professor_id = %s OR id_professor = %s
                    ''',
                    (cid, cid, cid),
                )
                row['desafios'] = c.fetchone()['n']
            except Exception as e:
                conn.rollback()
                try:
                    c.execute(
                        '''
                        SELECT COUNT(*)::int AS n FROM desafios
                         WHERE id_clie = %s
                        ''',
                        (cid,),
                    )
                    row['desafios'] = c.fetchone()['n']
                except Exception as e2:
                    conn.rollback()
                    row['desafios'] = None
                    row['desafios_err'] = str(e2)[:120]

            # aulas
            try:
                c.execute(
                    '''
                    SELECT COUNT(*)::int AS n FROM aula
                     WHERE id_clie = %s OR professor_id = %s
                    ''',
                    (cid, cid),
                )
                row['aulas'] = c.fetchone()['n']
            except Exception:
                conn.rollback()
                try:
                    c.execute(
                        '''
                        SELECT COUNT(*)::int AS n FROM aulas
                         WHERE id_clie = %s
                        ''',
                        (cid,),
                    )
                    row['aulas'] = c.fetchone()['n']
                except Exception as e2:
                    conn.rollback()
                    row['aulas'] = None
                    row['aulas_err'] = str(e2)[:120]

            # agenda
            try:
                c.execute(
                    '''
                    SELECT COUNT(*)::int AS n FROM agenda_evento
                     WHERE id_clie = %s OR professor_id = %s
                    ''',
                    (cid, cid),
                )
                row['agenda'] = c.fetchone()['n']
            except Exception:
                conn.rollback()
                try:
                    c.execute(
                        '''
                        SELECT COUNT(*)::int AS n FROM agenda_eventos
                         WHERE id_clie = %s
                        ''',
                        (cid,),
                    )
                    row['agenda'] = c.fetchone()['n']
                except Exception as e2:
                    conn.rollback()
                    row['agenda'] = None
                    row['agenda_err'] = str(e2)[:80]

            row['mail_masked'] = mask(row.get('mail_clie'))
            row['mail'] = (row.get('mail_clie') or '').strip().lower()
            del row['mail_clie']

        # 3 desafios de 15/09
        desafios_1509 = []
        for sql in [
            '''
            SELECT d.id, d.id_clie, c.mail_clie, d.created_at::date AS dia
              FROM desafio d
              LEFT JOIN ctdi_clie c ON c.id_clie = d.id_clie
             WHERE d.created_at::date = DATE '2025-09-15'
             ORDER BY d.id
            ''',
            '''
            SELECT d.id, d.id_clie, c.mail_clie, d.criado_em::date AS dia
              FROM desafio d
              LEFT JOIN ctdi_clie c ON c.id_clie = d.id_clie
             WHERE d.criado_em::date = DATE '2025-09-15'
             ORDER BY d.id
            ''',
            '''
            SELECT d.id, d.id_clie, c.mail_clie, d.created_at::date AS dia
              FROM desafios d
              LEFT JOIN ctdi_clie c ON c.id_clie = d.id_clie
             WHERE d.created_at::date = DATE '2025-09-15'
             ORDER BY d.id
            ''',
            '''
            SELECT d.id, d.id_clie, c.mail_clie, d.created_at::date AS dia
              FROM desafio d
              LEFT JOIN ctdi_clie c ON c.id_clie = d.id_clie
             WHERE d.created_at::date = DATE '2024-09-15'
             ORDER BY d.id
            ''',
            '''
            SELECT table_name FROM information_schema.tables
             WHERE table_schema='public' AND table_name ILIKE '%desaf%'
             ORDER BY 1
            ''',
        ]:
            try:
                c.execute(sql)
                rows = [dict(r) for r in c.fetchall()]
                if 'table_name' in (rows[0] if rows else {}):
                    out['desafio_tables'] = rows
                else:
                    for r in rows:
                        r['mail_masked'] = mask(r.get('mail_clie'))
                        if 'mail_clie' in r:
                            del r['mail_clie']
                    desafios_1509 = rows
                    out['desafios_1509_sql'] = sql.strip().split('\n')[1][:80]
                    break
            except Exception as e:
                conn.rollback()
                out.setdefault('desafios_1509_errs', []).append(str(e)[:160])

        out['contas'] = contas
        out['desafios_1509'] = desafios_1509

        # mark
        c.execute(
            'UPDATE ctdi_clie SET is_test=true WHERE id_clie = ANY(%s) RETURNING id_clie, COALESCE(is_test,false) AS is_test',
            ([4, 15, 20, 999],),
        )
        out['marked'] = [dict(r) for r in c.fetchall()]
        conn.commit()

print(json.dumps(out, ensure_ascii=False, default=str))
"""


def main() -> int:
    print("override_bytes", len(CODE), file=sys.stderr)
    ecs = boto3.client("ecs", region_name="us-east-2")
    network, td = service_network(ecs)
    run_python(ecs, td, network, CODE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
