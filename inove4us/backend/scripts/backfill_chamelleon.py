"""Reenvia turmas ativas e aulas de uma instituição para o Chamelleon.

Somente leitura no banco do B2C. A única saída é o HTTP do webhook.
Pode ser interrompido entre lotes: o que já foi aceito permanece, o resto não corre.

Uso:
  python scripts/backfill_chamelleon.py --instituicao <id> --desde 2026-10-01
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psycopg2.extras import RealDictCursor

from chamelleon_outbound import bridge_enabled, dispatch_now
from db import get_conn

_BATCH = 40
_PAUSE_SEC = 0.3


def main() -> int:
    parser = argparse.ArgumentParser(description="Carga inicial inove4us → Chamelleon")
    parser.add_argument("--instituicao", required=True)
    parser.add_argument("--desde", default="")
    args = parser.parse_args()
    if not bridge_enabled():
        print("Ponte desligada. Defina CHAMELLEON_BRIDGE_ENABLED=true e o segredo.")
        return 0
    since = _since(args.desde)
    instituicao = str(args.instituicao).strip()
    try:
        classes = _classes(instituicao)
        lessons = _lessons(instituicao, since)
    except KeyboardInterrupt:
        print("Interrompido antes do envio.")
        return 0
    sent = _send("CLASS_UPSERT", classes)
    sent += _send_lessons(lessons)
    print(f"enviados={sent} turmas={len(classes)} aulas={len(lessons)} desde={since.isoformat()}")
    return 0


def _send(event_type: str, rows: list[dict]) -> int:
    sent = 0
    for offset in range(0, len(rows), _BATCH):
        chunk = rows[offset : offset + _BATCH]
        for row in chunk:
            result = dispatch_now(event_type, row)
            if result.get("ok"):
                sent += 1
        if offset + _BATCH < len(rows):
            time.sleep(_PAUSE_SEC)
    return sent


def _send_lessons(rows: list[dict]) -> int:
    sent = 0
    for offset in range(0, len(rows), _BATCH):
        chunk = rows[offset : offset + _BATCH]
        for row in chunk:
            status = str(row.get("status") or "")
            event = "LESSON_COMPLETED" if status == "realizado" else "LESSON_PLANNED"
            if dispatch_now(event, row).get("ok"):
                sent += 1
            occ = str(row.get("ocorrencia_tipo") or "")
            if occ in ("substituicao", "interrompida") and dispatch_now("LESSON_OCCURRENCE", row).get("ok"):
                sent += 1
        if offset + _BATCH < len(rows):
            time.sleep(_PAUSE_SEC)
    return sent


def _classes(instituicao: str) -> list[dict]:
    sql = """
        SELECT c.instituicao_b2b_id::text AS instituicao_id,
               t.id AS turma_id,
               t.nome AS turma_nome,
               t.turno,
               t.school_turma_id::text AS school_turma_id,
               TRUE AS ativo
          FROM public.inove_turmas t
          JOIN public.inove_cursos cu ON cu.id = t.curso_id
          JOIN public.inove_periodos_letivos p ON p.id = cu.periodo_letivo_id
          JOIN public.inove_instituicoes i ON i.id = p.instituicao_id
          JOIN public.ctdi_clie c ON c.id_clie = i.id_clie
         WHERE c.instituicao_b2b_id::text = %s
           AND t.ativo IS TRUE
         ORDER BY t.id
    """
    return _select(sql, (instituicao,))


def _lessons(instituicao: str, since: date) -> list[dict]:
    sql = """
        SELECT c.instituicao_b2b_id::text AS instituicao_id,
               a.id AS id_aula,
               a.id_evento_agenda AS id_evento,
               COALESCE(a.data_conclusao, a.data_planejada)::text AS data,
               a.turma_nome,
               t.id AS turma_id,
               t.turno,
               t.school_turma_id::text AS school_turma_id,
               d.nome AS disciplina_nome,
               CASE
                   WHEN lower(a.status) IN ('realizado', 'concluido', 'concluído') THEN 'realizado'
                   WHEN lower(a.status) IN ('em_execucao', 'em execução') THEN 'em_execucao'
                   ELSE 'planejado'
               END AS status,
               CASE WHEN NULLIF(btrim(a.dinamica_ativa_id), '') IS NULL THEN 'não' ELSE 'sim' END
                   AS metodologia_ativa,
               NULLIF(btrim(a.dinamica_ativa_id), '') AS metodologia_nome,
               e.ocorrencia_tipo,
               a.id_clie AS professor_id,
               c.nome_clie AS professor_nome
          FROM public.inove_aulas_simples a
          JOIN public.ctdi_clie c ON c.id_clie = a.id_clie
          LEFT JOIN public.inove_turmas t
            ON lower(btrim(t.nome)) = lower(btrim(a.turma_nome))
          LEFT JOIN public.inove_disciplinas d ON d.id = a.disciplina_id
          LEFT JOIN public.inove_agenda_eventos e ON e.id_evento = a.id_evento_agenda
         WHERE c.instituicao_b2b_id::text = %s
           AND a.status IS DISTINCT FROM 'draft'
           AND COALESCE(a.data_planejada, a.data_conclusao) >= %s
         ORDER BY a.id
    """
    try:
        return _select(sql, (instituicao, since))
    except Exception as exc:
        if "ocorrencia_tipo" not in str(exc):
            raise
        print("Agenda local sem ocorrencia_tipo. Aulas seguem sem ocorrência.")
        sql = sql.replace("e.ocorrencia_tipo,", "NULL::text AS ocorrencia_tipo,")
        return _select(sql, (instituicao, since))


def _select(sql: str, params: tuple) -> list[dict]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]


def _since(raw: str) -> date:
    text = str(raw or "").strip()
    if text:
        return date.fromisoformat(text[:10])
    return date.today() - timedelta(days=60)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrompido.")
        raise SystemExit(0)
