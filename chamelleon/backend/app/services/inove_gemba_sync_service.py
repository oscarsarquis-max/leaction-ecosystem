"""Lê aulas problemáticas do inove4us e abre o ciclo Kaizen no Chamelleon.

A conexão usa INOVE4US_DATABASE_URL. Use uma credencial Postgres com permissão
apenas de SELECT (role read-only). Não use a senha de aplicação do inove4us.
Esta conexão nunca executa INSERT, UPDATE ou DELETE: a sessão é readonly.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import unquote, urlparse

from app.database.models import db
from app.models.inove_sync_models import InoveSyncCursor, InoveSyncedLesson
from app.models.operational_models import OperationalSite
from app.services.gemba_ingestion_service import GembaIngestionService
from app.services.gemba_point_service import ensure_gemba_point, normalize_point_key

logger = logging.getLogger(__name__)

# Decisão a revisar com a operação: não há grau de urgência no inove4us.
# substituicao = atenção operacional; interrompida = problema ativo na aula.
SEVERITY_BY_TIPO = {
    "substituicao": "Atencao",
    "interrompida": "Alerta",
}
PROBLEM_TYPES = frozenset(SEVERITY_BY_TIPO)
_WRITE_SQL = re.compile(
    r"\b(insert|update|delete|alter|drop|create|truncate|grant|revoke|copy|comment)\b",
    re.IGNORECASE,
)

_LESSON_SQL = """
SELECT e.id_evento,
       e.data_evento,
       e.titulo,
       e.turma,
       e.disciplina_id,
       e.ocorrencia_tipo,
       e.ocorrencia_nota,
       c.instituicao_b2b_id::text AS instituicao_b2b_id,
       COALESCE(e.meta_json->>'instituicao_id', '') AS instituicao_local_id,
       a.turma_nome,
       a.disciplina_id AS aula_disciplina_id,
       COALESCE(
           NULLIF(btrim(a.turma_nome), ''),
           NULLIF(btrim(e.turma), ''),
           NULLIF(btrim(e.meta_json->>'turma'), '')
       ) AS turma_nome_resolvida,
       COALESCE(
           NULLIF(btrim(d.nome), ''),
           NULLIF(btrim(e.meta_json->>'disciplina_nome'), ''),
           ''
       ) AS nome_disciplina,
       NULLIF(btrim(e.meta_json->>'professor_b2c_id'), '') AS professor_b2c_id,
       CASE
           WHEN NULLIF(btrim(prof_b2c.nome_clie), '') IS NOT NULL THEN btrim(prof_b2c.nome_clie)
           WHEN e.id_clie_responsavel IS NOT NULL
            AND e.id_clie_responsavel IS DISTINCT FROM e.id_clie
           THEN COALESCE(btrim(prof_resp.nome_clie), '')
           ELSE ''
       END AS professor_nome
  FROM public.inove_agenda_eventos e
  JOIN public.ctdi_clie c ON c.id_clie = e.id_clie
  LEFT JOIN public.inove_aulas_simples a ON a.id_evento_agenda = e.id_evento
  LEFT JOIN public.inove_disciplinas d
         ON d.id = COALESCE(e.disciplina_id, a.disciplina_id)
  LEFT JOIN public.ctdi_clie prof_b2c
         ON prof_b2c.id_clie::text = NULLIF(btrim(e.meta_json->>'professor_b2c_id'), '')
  LEFT JOIN public.ctdi_clie prof_resp
         ON prof_resp.id_clie = e.id_clie_responsavel
 WHERE e.ocorrencia_tipo IN ('interrompida', 'substituicao')
 ORDER BY e.id_evento
"""

_TURMAS_SQL = """
SELECT t.id AS turma_id,
       t.nome AS turma_nome,
       t.turno,
       t.ativo,
       c.instituicao_b2b_id::text AS instituicao_b2b_id
  FROM public.inove_turmas t
  JOIN public.inove_cursos cu ON cu.id = t.curso_id
  JOIN public.inove_periodos_letivos p ON p.id = cu.periodo_letivo_id
  JOIN public.inove_instituicoes i ON i.id = p.instituicao_id
  JOIN public.ctdi_clie c ON c.id_clie = i.id_clie
 WHERE c.instituicao_b2b_id::text = ANY(%s)
"""

_AULAS_SQL = """
SELECT t.id AS turma_id,
       a.status,
       a.data_planejada,
       a.data_conclusao,
       NULLIF(btrim(a.dinamica_ativa_id), '') AS dinamica_ativa_id,
       e.ocorrencia_tipo,
       COALESCE(e.data_evento, a.data_planejada) AS data_evento,
       c.instituicao_b2b_id::text AS instituicao_b2b_id
  FROM public.inove_aulas_simples a
  JOIN public.ctdi_clie c ON c.id_clie = a.id_clie
  JOIN public.inove_turmas t
    ON lower(btrim(t.nome)) = lower(btrim(a.turma_nome))
  JOIN public.inove_cursos cu ON cu.id = t.curso_id
  JOIN public.inove_periodos_letivos p ON p.id = cu.periodo_letivo_id
  JOIN public.inove_instituicoes i ON i.id = p.instituicao_id AND i.id_clie = c.id_clie
  LEFT JOIN public.inove_agenda_eventos e ON e.id_evento = a.id_evento_agenda
 WHERE c.instituicao_b2b_id::text = ANY(%s)
   AND a.status IS DISTINCT FROM 'draft'
"""


class InoveGembaSyncService:
    def fetch_problem_lessons(self) -> list[dict[str, Any]]:
        """SELECT único. A sessão Postgres é somente leitura."""
        conn = self._connect_readonly()
        try:
            from psycopg2.extras import RealDictCursor

            cur = conn.cursor(cursor_factory=RealDictCursor)
            columns = self._table_columns(cur, "inove_agenda_eventos")
            if "ocorrencia_tipo" not in columns or "ocorrencia_nota" not in columns:
                logger.warning(
                    "O banco do inove4us ainda não tem ocorrencia_tipo/ocorrencia_nota. "
                    "Nada a importar até o próprio inove4us gravar essas colunas."
                )
                return []
            self._execute_select(cur, _LESSON_SQL, None)
            return [dict(row) for row in cur.fetchall()]
        finally:
            conn.close()

    def count_rows(self, table: str) -> int:
        """Contagem somente leitura, usada para provar que a sync não grava na origem."""
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", table):
            raise ValueError("Tabela inválida.")
        conn = self._connect_readonly()
        try:
            cur = conn.cursor()
            self._execute_select(cur, f"SELECT count(*) FROM public.{table}", None)
            return int(cur.fetchone()[0])
        finally:
            conn.close()

    def fetch_linked_ids(self) -> list[str]:
        from app.services.inove_school_sync import linked_sites

        return [site.inove_instituicao_id for site in linked_sites() if site.inove_instituicao_id]

    def fetch_turmas(self, instituicao_ids: list[str] | None = None) -> list[dict[str, Any]]:
        ids = self.fetch_linked_ids() if instituicao_ids is None else instituicao_ids
        if not ids:
            return []
        return self._fetch_rows(_TURMAS_SQL, (ids,), "inove_turmas")

    def fetch_aulas(self, instituicao_ids: list[str] | None = None) -> list[dict[str, Any]]:
        ids = self.fetch_linked_ids() if instituicao_ids is None else instituicao_ids
        if not ids:
            return []
        return self._fetch_rows(_AULAS_SQL, (ids,), "inove_aulas_simples")

    def sync(
        self,
        *,
        rows: list[dict[str, Any]] | None = None,
        turmas: list[dict[str, Any]] | None = None,
        aulas: list[dict[str, Any]] | None = None,
        commit: bool = True,
    ) -> dict[str, Any]:
        """Processa ocorrências, turmas e a semana. Sem scheduler interno."""
        from app.services.inove_school_sync import (
            _site_for,
            apply_turmas,
            apply_weekly,
            refresh_school_metrics,
        )

        lessons = self.fetch_problem_lessons() if rows is None else rows
        created = 0
        skipped = 0
        unmapped = 0
        escalated = 0
        points_created = 0
        without_turma = 0
        ingestion = GembaIngestionService()

        for row in lessons:
            source_id = int(row["id_evento"])
            tipo = str(row.get("ocorrencia_tipo") or "").strip().lower()
            if tipo not in PROBLEM_TYPES:
                skipped += 1
                continue
            if InoveSyncedLesson.query.filter_by(source_event_id=source_id).first():
                skipped += 1
                continue

            instituicao_key = self._institution_key(row)
            site = self._site_for(instituicao_key) if instituicao_key else None
            self._advance_cursor(instituicao_key or "sem-instituicao", source_id)

            if site is None:
                unmapped += 1
                logger.warning(
                    "Aula inove %s da instituição %s sem unidade mapeada. "
                    "Fica registrada para vínculo manual.",
                    source_id,
                    instituicao_key or "(vazia)",
                )
                db.session.add(
                    InoveSyncedLesson(
                        source_event_id=source_id,
                        instituicao_key=instituicao_key or "sem-instituicao",
                        status="unmapped",
                        operational_site_id=None,
                        detail=self._detail(row),
                    )
                )
                continue

            turma_nome = str(
                row.get("turma_nome_resolvida") or row.get("turma_nome") or row.get("turma") or ""
            ).strip()
            disciplina_nome = str(row.get("nome_disciplina") or "").strip()
            professor_nome = str(row.get("professor_nome") or "").strip()
            point = None
            if turma_nome:
                point, created_point = ensure_gemba_point(
                    tenant_id=site.tenant_id,
                    operational_site_id=site.id,
                    kind="turma",
                    name=turma_nome,
                    external_key=normalize_point_key(turma_nome),
                )
                if created_point:
                    points_created += 1
            else:
                without_turma += 1

            payload = {
                "tenant_id": str(site.tenant_id),
                "operational_site_id": str(site.id),
                "event_date": self._event_date(row.get("data_evento")),
                "ocorrencia_tipo": tipo,
                "severity": SEVERITY_BY_TIPO[tipo],
                "title": self._title(row, tipo),
                "description": self._description(row),
                "source_event_id": source_id,
                "instituicao_id": instituicao_key,
            }
            if point is not None:
                payload["gemba_point_id"] = str(point.id)
                payload["turma_nome"] = turma_nome
            if disciplina_nome:
                payload["disciplina_nome"] = disciplina_nome
            if professor_nome:
                payload["professor_nome"] = professor_nome
            result = ingestion.ingest_inove_event(payload)
            db.session.add(
                InoveSyncedLesson(
                    source_event_id=source_id,
                    instituicao_key=instituicao_key,
                    status="ingested",
                    operational_site_id=site.id,
                    gemba_event_id=result.event.id,
                    detail=self._detail(row),
                )
            )
            created += 1
            escalated += len(result.escalated_tickets)

        turma_rows = self.fetch_turmas() if turmas is None else turmas
        aula_rows = self.fetch_aulas() if aulas is None else aulas
        turma_summary = apply_turmas(turma_rows)
        weekly_summary = apply_weekly(aula_rows, turma_rows)
        tenant_ids: set = set()
        for row in list(turma_rows) + list(aula_rows) + list(lessons):
            site = _site_for(
                str(row.get("instituicao_b2b_id") or row.get("instituicao_local_id") or "")
            )
            if site is not None:
                tenant_ids.add(site.tenant_id)
        checkins = refresh_school_metrics(tenant_ids)

        if commit:
            db.session.commit()
        else:
            db.session.flush()

        return {
            "read": len(lessons),
            "created": created,
            "skipped": skipped,
            "unmapped": unmapped,
            "escalated": escalated,
            "points_created": points_created,
            "without_turma": without_turma,
            "tickets_opened": escalated,
            "turmas_lidas": len(turma_rows),
            "aulas_lidas": len(aula_rows),
            "checkins": checkins,
            **turma_summary,
            **weekly_summary,
        }

    def _fetch_rows(self, sql: str, params, table: str) -> list[dict[str, Any]]:
        conn = self._connect_readonly()
        try:
            from psycopg2.extras import RealDictCursor

            cur = conn.cursor(cursor_factory=RealDictCursor)
            columns = self._table_columns(cur, table)
            if not columns:
                logger.warning("O banco do inove4us não tem a tabela %s. Nada a importar.", table)
                return []
            self._execute_select(cur, sql, params)
            return [dict(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def _table_columns(cls, cur, table: str) -> set[str]:
        cls._execute_select(
            cur,
            """
            SELECT column_name
              FROM information_schema.columns
             WHERE table_schema = 'public' AND table_name = %s
            """,
            (table,),
        )
        return {row["column_name"] if isinstance(row, dict) else row[0] for row in cur.fetchall()}

    @staticmethod
    def _execute_select(cur, sql: str, params) -> None:
        if _WRITE_SQL.search(sql):
            raise RuntimeError("A conexão do inove4us aceita somente SELECT.")
        cur.execute(sql, params)

    @staticmethod
    def _connect_readonly():
        # Credencial recomendada: role com GRANT SELECT apenas. Não reutilize o usuário da aplicação.
        database_url = os.getenv("INOVE4US_DATABASE_URL")
        if not database_url:
            raise RuntimeError("INOVE4US_DATABASE_URL não configurada.")
        import psycopg2

        parsed = urlparse(database_url)
        dbname = (parsed.path or "").lstrip("/").split("?")[0]
        conn = psycopg2.connect(
            host=parsed.hostname or "127.0.0.1",
            port=parsed.port or 5432,
            dbname=dbname,
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            client_encoding="UTF8",
        )
        conn.set_session(readonly=True, autocommit=True)
        return conn

    @staticmethod
    def _institution_key(row: dict[str, Any]) -> str:
        for field in ("instituicao_b2b_id", "instituicao_local_id"):
            value = str(row.get(field) or "").strip()
            if value and value.lower() != "none":
                return value
        return ""

    @staticmethod
    def _site_for(instituicao_key: str) -> OperationalSite | None:
        return (
            OperationalSite.query.filter_by(
                inove_instituicao_id=instituicao_key,
                is_active=True,
            )
            .order_by(OperationalSite.created_at.asc())
            .first()
        )

    @staticmethod
    def _advance_cursor(instituicao_key: str, source_id: int) -> None:
        cursor = db.session.get(InoveSyncCursor, instituicao_key)
        if cursor is None:
            db.session.add(
                InoveSyncCursor(instituicao_key=instituicao_key[:64], last_event_id=source_id)
            )
            return
        if source_id > cursor.last_event_id:
            cursor.last_event_id = source_id

    @staticmethod
    def _event_date(value: Any) -> str:
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = str(value or "").strip()
        return text[:10] if text else date.today().isoformat()

    @staticmethod
    def _title(row: dict[str, Any], tipo: str) -> str:
        turma = str(
            row.get("turma_nome_resolvida") or row.get("turma_nome") or row.get("turma") or "turma"
        ).strip()
        label = "Aula interrompida" if tipo == "interrompida" else "Aula em substituição"
        return f"{label} — {turma}"[:255]

    @staticmethod
    def _description(row: dict[str, Any]) -> str:
        turma = str(
            row.get("turma_nome_resolvida") or row.get("turma_nome") or row.get("turma") or ""
        ).strip()
        disciplina = str(row.get("nome_disciplina") or "").strip()
        professor = str(row.get("professor_nome") or "").strip()
        nota = str(row.get("ocorrencia_nota") or "").strip()
        parts = []
        if turma:
            parts.append(f"Turma: {turma}")
        if disciplina:
            parts.append(f"Disciplina: {disciplina}")
        if professor:
            parts.append(f"Professor: {professor}")
        if nota:
            parts.append(f"Nota do professor: {nota}")
        titulo = str(row.get("titulo") or "").strip()
        if titulo:
            parts.append(f"Aula: {titulo}")
        return "\n".join(parts)

    @staticmethod
    def _detail(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id_evento": int(row["id_evento"]),
            "ocorrencia_tipo": row.get("ocorrencia_tipo"),
            "instituicao_b2b_id": row.get("instituicao_b2b_id"),
            "instituicao_local_id": row.get("instituicao_local_id"),
        }
