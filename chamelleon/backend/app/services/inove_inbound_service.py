"""Recebe o webhook do inove4us e recalcula a semana a partir do que já está guardado.

Um evento sozinho não soma nem apaga a semana: a turma e a semana saem do último
retrato de cada aula e de cada turma. Sem escola ligada, o evento fica pendente.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
from base64 import urlsafe_b64decode
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func

from app.database.models import db
from app.models.inove_inbound_models import InoveInboundEvent
from app.models.kaizen_models import GembaPoint
from app.services.inove_gemba_sync_service import InoveGembaSyncService
from app.services.inove_school_sync import (
    apply_lessons,
    apply_turmas,
    apply_weekly,
    refresh_school_metrics,
)

logger = logging.getLogger(__name__)

ISSUER = "inove4us"
AUDIENCE = "chamelleon"
MAX_BODY_BYTES = 32 * 1024
EVENTS = frozenset(
    {
        "LESSON_PLANNED",
        "LESSON_UPDATED",
        "LESSON_COMPLETED",
        "LESSON_OCCURRENCE",
        "CLASS_UPSERT",
        "CLASS_DEACTIVATED",
    }
)
LESSON_EVENTS = frozenset(
    {"LESSON_PLANNED", "LESSON_UPDATED", "LESSON_COMPLETED", "LESSON_OCCURRENCE"}
)
CLASS_EVENTS = frozenset({"CLASS_UPSERT", "CLASS_DEACTIVATED"})
ALLOWED_FIELDS = frozenset(
    {
        "instituicao_id",
        "id_evento",
        "id_aula",
        "data",
        "semana_referencia",
        "turma_nome",
        "school_turma_id",
        "turno",
        "disciplina_nome",
        "status",
        "metodologia_ativa",
        "metodologia_nome",
        "ocorrencia_tipo",
        "professor_id",
        "professor_nome",
        "turma_id",
        "ativo",
    }
)


def shared_secret() -> str:
    return (os.getenv("INOVE4US_CHAMELLEON_SHARED_SECRET") or "").strip()


def verify_token(token: str) -> dict[str, Any]:
    """HS256. Qualquer falha sobe ValueError, sem detalhe para a resposta HTTP."""
    secret = shared_secret()
    if not secret:
        raise LookupError("secret")
    parts = str(token or "").split(".")
    if len(parts) != 3 or not all(parts):
        raise ValueError("token")
    signing = f"{parts[0]}.{parts[1]}".encode("ascii")
    try:
        header = json.loads(_b64(parts[0]))
        signature = _b64(parts[2])
        claims = json.loads(_b64(parts[1]))
    except (ValueError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("token") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise ValueError("token")
    if not isinstance(claims, dict):
        raise ValueError("token")
    expected = hmac.new(secret.encode("utf-8"), signing, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, signature):
        raise ValueError("token")
    if str(claims.get("iss") or "") != ISSUER or str(claims.get("aud") or "") != AUDIENCE:
        raise ValueError("token")
    try:
        expires = int(claims.get("exp") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("token") from exc
    if expires < int(time.time()):
        raise ValueError("token")
    return claims


def accept(claims: dict[str, Any]) -> tuple[str, str]:
    """Grava o evento e devolve (status, instituicao_id). Recusa jti repetido."""
    jti = str(claims.get("jti") or "").strip()
    if not jti or len(jti) > 64:
        raise ValueError("token")
    if InoveInboundEvent.query.filter_by(jti=jti).first() is not None:
        raise FileExistsError("jti")
    event_type = str(claims.get("event_type") or "").strip()
    payload = _sanitize(claims.get("payload"))
    instituicao_id = str(payload.get("instituicao_id") or "").strip()[:64]
    if event_type not in EVENTS or not instituicao_id:
        _store(jti, event_type or "desconhecido", instituicao_id or "-", payload, "ignorado", jti)
        return "ignorado", instituicao_id
    key = _business_key(event_type, payload)
    already = (
        InoveInboundEvent.query.filter_by(idempotency_key=key)
        .filter(InoveInboundEvent.status.in_(("pendente", "processado")))
        .first()
    )
    status = "ignorado" if already is not None else "pendente"
    _store(jti, event_type, instituicao_id, payload, status, key)
    if status == "pendente":
        try:
            process_institution(instituicao_id)
        except Exception:
            logger.exception("evento inove4us ficou pendente")
            db.session.rollback()
    return status, instituicao_id


def process_institution(instituicao_id: str) -> dict[str, Any]:
    """Aplica o que está pendente. Sem escola ligada, não muda o status."""
    from app.services.inove_school_sync import _site_for

    key = str(instituicao_id or "").strip()
    site = _site_for(key)
    if not key or site is None:
        waiting = InoveInboundEvent.query.filter_by(instituicao_id=key, status="pendente").count()
        return {"pending": waiting, "processed": 0}
    from app.services.field_operations_profile_service import accepts_inove

    if not accepts_inove(site):
        now = datetime.now(timezone.utc)
        reason = "Empresa ligada não é de educação; evento não aplicado."
        ignored = 0
        pending_rows = (
            InoveInboundEvent.query.filter_by(instituicao_id=key)
            .filter(InoveInboundEvent.status.in_(("pendente", "processado")))
            .all()
        )
        for row in pending_rows:
            row.status = "ignorado"
            row.error = reason
            row.processed_at = now
            ignored += 1
        db.session.commit()
        return {"pending": 0, "processed": 0, "ignored": ignored}
    rows = (
        InoveInboundEvent.query.filter_by(instituicao_id=key)
        .filter(InoveInboundEvent.status.in_(("pendente", "processado")))
        .order_by(InoveInboundEvent.received_at.asc(), InoveInboundEvent.id.asc())
        .all()
    )
    turmas: dict[int, dict[str, Any]] = {}
    aulas: dict[str, dict[str, Any]] = {}
    occurrences: list[dict[str, Any]] = []
    for row in rows:
        payload = row.payload or {}
        if row.event_type in CLASS_EVENTS:
            turma_id = _int_id(payload.get("turma_id"))
            if turma_id is None:
                continue
            turmas[turma_id] = _turma_row(key, payload, active=row.event_type != "CLASS_DEACTIVATED")
        elif row.event_type in LESSON_EVENTS:
            lesson_key = str(payload.get("id_aula") or payload.get("id_evento") or row.jti)
            current = _aula_row(key, payload)
            current["external_lesson_id"] = lesson_key
            aulas[lesson_key] = _merge_aula(aulas.get(lesson_key), current)
            turma_id = _int_id(payload.get("turma_id"))
            if turma_id is not None and turma_id not in turmas:
                turmas[turma_id] = _turma_row(key, payload, active=True)
            if row.event_type == "LESSON_OCCURRENCE":
                occurrences.append(_occurrence_row(key, payload))
    turma_rows = list(turmas.values())
    aula_rows = list(aulas.values())
    apply_turmas(turma_rows)
    apply_weekly(aula_rows, turma_rows)
    apply_lessons(aula_rows, turma_rows)
    for item in occurrences:
        point = _point_for(item)
        if point is not None:
            item["gemba_point_id"] = str(point.id)
    InoveGembaSyncService().sync(
        rows=occurrences,
        turmas=[],
        aulas=[],
        commit=False,
    )
    site = _site_for(key)
    if site is not None:
        refresh_school_metrics({site.tenant_id})
    now = datetime.now(timezone.utc)
    processed = 0
    for row in rows:
        if row.status == "pendente":
            row.status = "processado"
            row.processed_at = now
            row.error = None
            processed += 1
    db.session.commit()
    return {"pending": 0, "processed": processed, "turmas": len(turma_rows), "aulas": len(aula_rows)}


def process_pending() -> dict[str, Any]:
    """Reprocessa pendências locais. Não abre o banco do inove4us."""
    ids = [
        row[0]
        for row in db.session.query(InoveInboundEvent.instituicao_id)
        .filter_by(status="pendente")
        .distinct()
        .all()
    ]
    processed = 0
    still = 0
    for instituicao_id in ids:
        summary = process_institution(instituicao_id)
        processed += int(summary.get("processed") or 0)
        still += int(summary.get("pending") or 0)
    return {"instituicoes": len(ids), "processed": processed, "pending": still}


def last_sync_at(instituicao_id: str | None) -> str | None:
    key = str(instituicao_id or "").strip()
    if not key:
        return None
    moment = (
        db.session.query(func.max(InoveInboundEvent.processed_at))
        .filter_by(instituicao_id=key, status="processado")
        .scalar()
    )
    if moment is None:
        return None
    return moment.isoformat()


def _store(jti, event_type, instituicao_id, payload, status, key) -> None:
    db.session.add(
        InoveInboundEvent(
            jti=jti[:64],
            event_type=event_type[:40],
            instituicao_id=(instituicao_id or "-")[:64],
            idempotency_key=key[:180],
            payload=payload,
            status=status,
        )
    )
    db.session.commit()


def _sanitize(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    clean: dict[str, Any] = {}
    for field in ALLOWED_FIELDS:
        if field not in payload or payload[field] is None:
            continue
        value = payload[field]
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        clean[field] = value
    return clean


def _business_key(event_type: str, payload: dict[str, Any]) -> str:
    entity = payload.get("id_aula") or payload.get("id_evento") or payload.get("turma_id") or ""
    version = "|".join(
        str(payload.get(field) or "")
        for field in (
            "status",
            "ocorrencia_tipo",
            "ativo",
            "turma_nome",
            "data",
            "metodologia_ativa",
            "school_turma_id",
        )
    )
    return f"{event_type}:{entity}:{version}"[:180]


def _turma_row(instituicao_id: str, payload: dict[str, Any], *, active: bool) -> dict[str, Any]:
    ativo = active and payload.get("ativo") is not False
    return {
        "instituicao_b2b_id": instituicao_id,
        "turma_id": _int_id(payload.get("turma_id")),
        "turma_nome": payload.get("turma_nome") or "",
        "turno": payload.get("turno") or "",
        "ativo": ativo,
    }


def _merge_aula(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    """O evento novo manda no estado. Não apaga metodologia nem ocorrência que ele não trouxe."""
    if not previous:
        return current
    merged = dict(previous)
    merged.update(current)
    for field in (
        "dinamica_ativa_id",
        "ocorrencia_tipo",
        "disciplina_nome",
        "professor_nome",
        "metodologia_nome",
        "external_lesson_id",
        "status",
        "data_planejada",
        "data_evento",
        "data_conclusao",
    ):
        if not current.get(field) and previous.get(field):
            merged[field] = previous[field]
    return merged


def _aula_row(instituicao_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    status = str(payload.get("status") or "").strip().lower()
    day = payload.get("data")
    method = str(payload.get("metodologia_ativa") or "").strip().lower() == "sim"
    return {
        "instituicao_b2b_id": instituicao_id,
        "turma_id": _int_id(payload.get("turma_id")),
        "status": status or "",
        "data_planejada": day,
        "data_conclusao": day if status == "realizado" else None,
        "dinamica_ativa_id": payload.get("metodologia_nome") if method else "",
        "ocorrencia_tipo": payload.get("ocorrencia_tipo") or "",
        "data_evento": day,
        "disciplina_nome": payload.get("disciplina_nome") or "",
        "professor_nome": payload.get("professor_nome") or "",
        "metodologia_nome": payload.get("metodologia_nome") or "",
    }


def _occurrence_row(instituicao_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    source = _int_id(payload.get("id_evento") or payload.get("id_aula"))
    if source is None:
        source = _stable_int(str(payload.get("turma_id") or "") + str(payload.get("data") or ""))
    return {
        "id_evento": source,
        "ocorrencia_tipo": payload.get("ocorrencia_tipo"),
        "data_evento": payload.get("data"),
        "instituicao_b2b_id": instituicao_id,
        "turma_nome": payload.get("turma_nome") or "",
        "nome_disciplina": payload.get("disciplina_nome") or "",
        "professor_nome": payload.get("professor_nome") or "",
        "turma_id": _int_id(payload.get("turma_id")),
    }


def _point_for(row: dict[str, Any]) -> GembaPoint | None:
    from app.services.inove_school_sync import _site_for, turma_key

    site = _site_for(str(row.get("instituicao_b2b_id") or ""))
    turma_id = _int_id(row.get("turma_id"))
    if site is None or turma_id is None:
        return None
    return GembaPoint.query.filter_by(
        operational_site_id=site.id,
        external_key=turma_key(turma_id),
    ).first()


def _int_id(value: Any) -> int | None:
    text = str(value or "").strip()
    if text.isdigit():
        return int(text)
    return None


def _stable_int(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)


def _b64(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return urlsafe_b64decode(segment + padding)
