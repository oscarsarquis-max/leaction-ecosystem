"""Abre o ciclo Kaizen a partir de ocorrências já recebidas por webhook.

A ponte não abre o banco do inove4us. O que chega sem escola ligada fica pendente
em inove_inbound_events e é reprocessado quando a escola é conectada.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime
from typing import Any

from app.database.models import db
from app.models.inove_sync_models import InoveSyncCursor, InoveSyncedLesson
from app.models.kaizen_models import GembaPoint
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

class InoveGembaSyncService:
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

        lessons = list(rows or [])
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
            point_id = str(row.get("gemba_point_id") or "").strip()
            if point_id:
                try:
                    point = db.session.get(GembaPoint, uuid.UUID(point_id))
                except (TypeError, ValueError):
                    point = None
            elif turma_nome:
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

        turma_rows = list(turmas or [])
        aula_rows = list(aulas or [])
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

    @staticmethod
    def _execute_select(cur, sql: str, params) -> None:
        """Recusa escrita. A ponte não abre mais conexão com o inove4us."""
        if cur is not None or _WRITE_SQL.search(sql or ""):
            raise RuntimeError("A ponte do inove4us não lê o banco de origem.")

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
