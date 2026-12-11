"""Saída inove4us B2C → Chamelleon. Desligada salvo CHAMELLEON_BRIDGE_ENABLED=true e segredo.

O envio corre num único trabalhador em segundo plano, depois da ação do professor, e nunca propaga erro.
Sem instituição no professor, não envia. O payload não leva aluno, PEI, relato nem texto de aula.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from typing import Any

import jwt
import requests

ISSUER = "inove4us"
AUDIENCE = "chamelleon"
_TIMEOUT_SEC = 3.0
_TOKEN_TTL_SEC = 600
_QUEUE_MAX = 500
_queue: queue.Queue = queue.Queue(maxsize=_QUEUE_MAX)
_worker_lock = threading.Lock()
_worker: threading.Thread | None = None
_FORBIDDEN = frozenset(
    {
        "aluno",
        "aluno_nome",
        "pei",
        "pei_adaptation_text",
        "relato",
        "relato_sala",
        "tema",
        "tema_aula",
        "conteudo",
        "objetivo",
        "adaptacao",
        "ocorrencia_nota",
        "nota_texto",
        "participantes",
        "plano_session",
        "kanban_state",
        "habilidades_bncc",
        "ementa_topico",
        "teacher_adaptation_text",
    }
)


def bridge_enabled() -> bool:
    flag = (os.getenv("CHAMELLEON_BRIDGE_ENABLED") or "").strip().lower()
    return flag == "true" and bool(_secret())


def webhook_url() -> str:
    explicit = (os.getenv("CHAMELLEON_WEBHOOK_URL") or "").strip()
    if explicit:
        return explicit
    env = (os.getenv("INOVE4US_ENV") or os.getenv("FLASK_ENV") or "").strip().lower()
    if env == "production":
        return "https://chamelleon.com.br/api/webhooks/inove4us"
    return "http://127.0.0.1:5010/api/webhooks/inove4us"


def notify_daily(user: dict | None, row: dict | None, *, created: bool = False) -> dict[str, Any]:
    if not bridge_enabled():
        return {"ok": False, "skipped": True}
    try:
        snapshot = _from_aula(user or {}, row or {}, created=created)
    except Exception as exc:
        _log(f"snapshot aula: {exc}")
        return {"ok": False, "skipped": True}
    return _enqueue(snapshot)


def notify_agenda(user: dict | None, *eventos: dict | None) -> dict[str, Any]:
    if not bridge_enabled():
        return {"ok": False, "skipped": True}
    queued = 0
    for evento in eventos:
        if not isinstance(evento, dict):
            continue
        try:
            snapshot = _from_agenda(user or {}, evento)
        except Exception as exc:
            _log(f"snapshot agenda: {exc}")
            continue
        if _enqueue(snapshot).get("queued"):
            queued += 1
    return {"ok": queued > 0, "queued": queued > 0, "skipped": queued == 0}


def notify_class_upsert(payload: dict | None, turma_id: int | None) -> dict[str, Any]:
    if not bridge_enabled() or turma_id is None:
        return {"ok": False, "skipped": True}
    body = payload if isinstance(payload, dict) else {}
    snapshot = {
        "events": ["CLASS_UPSERT"],
        "payload": _class_payload(body, turma_id, active=True),
    }
    return _enqueue(snapshot)


def notify_class_deactivated(id_clie: int, turma_id: int) -> dict[str, Any]:
    if not bridge_enabled():
        return {"ok": False, "skipped": True}
    snapshot = {"events": ["CLASS_DEACTIVATED"], "id_clie": int(id_clie), "turma_id": int(turma_id)}
    return _enqueue(snapshot)


def dispatch_now(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Envio bloqueante para o comando de carga. A rota do professor não usa isto."""
    if not bridge_enabled():
        return {"ok": False, "skipped": True}
    return _post(event_type, _only_allowed(payload))


def sign_bridge_jwt(*, event_type: str, payload: dict[str, Any]) -> str:
    secret = _secret()
    if not secret:
        raise RuntimeError("CHAMELLEON_B2C_SHARED_SECRET não configurado")
    now = int(time.time())
    return jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "jti": uuid.uuid4().hex,
            "event_type": event_type,
            "payload": _only_allowed(payload),
            "iat": now,
            "exp": now + _TOKEN_TTL_SEC,
        },
        secret,
        algorithm="HS256",
    )


def _enqueue(snapshot: dict[str, Any]) -> dict[str, Any]:
    payload = snapshot.get("payload")
    if isinstance(payload, dict) and not str(payload.get("instituicao_id") or "").strip():
        return {"ok": False, "skipped": True}
    _ensure_worker()
    try:
        _queue.put_nowait(snapshot)
    except queue.Full:
        _log("fila cheia; evento descartado")
        return {"ok": False, "skipped": True, "dropped": True}
    return {"ok": True, "queued": True}


def _ensure_worker() -> None:
    global _worker
    with _worker_lock:
        if _worker is not None and _worker.is_alive():
            return
        _worker = threading.Thread(target=_worker_loop, name="chamelleon-outbound", daemon=True)
        _worker.start()


def _worker_loop() -> None:
    while True:
        snapshot = _queue.get()
        try:
            _send_safe(snapshot)
        except Exception as exc:
            _log(f"trabalhador: {exc}")
        finally:
            _queue.task_done()


def _send_safe(snapshot: dict[str, Any]) -> None:
    try:
        if snapshot.get("events") == ["CLASS_DEACTIVATED"] and "payload" not in snapshot:
            snapshot = {
                "events": ["CLASS_DEACTIVATED"],
                "payload": _load_deactivated(int(snapshot["id_clie"]), int(snapshot["turma_id"])),
            }
        payload = snapshot.get("payload") if isinstance(snapshot.get("payload"), dict) else None
        if not payload or not str(payload.get("instituicao_id") or "").strip():
            return
        if snapshot.get("events") != ["CLASS_DEACTIVATED"]:
            payload = _enrich_lesson(payload)
        for event_type in snapshot.get("events") or []:
            _post(str(event_type), payload)
    except Exception as exc:
        _log(f"envio: {exc}")


def _post(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = _only_allowed(payload)
    if not str(body.get("instituicao_id") or "").strip():
        return {"ok": False, "skipped": True}
    try:
        token = sign_bridge_jwt(event_type=event_type, payload=body)
    except RuntimeError as exc:
        _log(str(exc))
        return {"ok": False, "skipped": True}
    url = webhook_url()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Inove4us-Event-Type": event_type,
    }
    try:
        res = requests.post(
            url,
            json={"event_type": event_type, "payload": body},
            headers=headers,
            timeout=_TIMEOUT_SEC,
        )
        ok = 200 <= res.status_code < 300
        if not ok:
            _log(f"{event_type} http={res.status_code}")
        return {"ok": ok, "status_code": res.status_code, "event_type": event_type}
    except requests.RequestException as exc:
        _log(f"{event_type} rede: {exc}")
        return {"ok": False, "error": "rede", "event_type": event_type}


def _from_aula(user: dict, row: dict, *, created: bool) -> dict[str, Any]:
    instituicao = str(user.get("instituicao_b2b_id") or "").strip()
    data = _date_text(row.get("data_planejada") or row.get("data_conclusao") or row.get("data"))
    status = _status(row.get("status"))
    occ = _occ(row.get("ocorrencia_tipo"))
    payload = {
        "instituicao_id": instituicao,
        "id_aula": row.get("id"),
        "id_evento": row.get("id_evento_agenda") or row.get("id_evento"),
        "data": data,
        "semana_referencia": _week(data),
        "turma_nome": _text(row.get("turma_nome") or row.get("turma")),
        "school_turma_id": _text(row.get("school_turma_id")),
        "turno": _text(row.get("turno")),
        "disciplina_nome": _text(row.get("disciplina_nome")),
        "status": status,
        "metodologia_ativa": "sim" if _text(row.get("dinamica_ativa_id")) else "não",
        "metodologia_nome": _text(row.get("dinamica_ativa_id") or row.get("metodologia_nome")),
        "ocorrencia_tipo": occ,
        "professor_id": user.get("id_clie"),
        "professor_nome": _text(user.get("nome_clie") or user.get("professor_nome")),
        "turma_id": row.get("turma_id"),
    }
    return {"events": _lesson_events(created=created, status=status, ocorrencia=occ), "payload": payload}


def _from_agenda(user: dict, evento: dict) -> dict[str, Any]:
    data = _date_text(evento.get("data_evento") or evento.get("data"))
    status = _status(evento.get("status"))
    if status == "planejado" and str(evento.get("status") or "").strip().lower() in ("concluido", "concluído", "realizado"):
        status = "realizado"
    occ = _occ(evento.get("ocorrencia_tipo"))
    payload = {
        "instituicao_id": str(user.get("instituicao_b2b_id") or "").strip(),
        "id_evento": evento.get("id_evento") or evento.get("id"),
        "data": data,
        "semana_referencia": _week(data),
        "turma_nome": _text(evento.get("turma") or evento.get("turma_nome")),
        "school_turma_id": _text(evento.get("school_turma_id")),
        "turno": _text(evento.get("turno")),
        "disciplina_nome": _text(evento.get("disciplina_nome")),
        "status": status,
        "metodologia_ativa": "sim" if _text(evento.get("dinamica_ativa_id") or evento.get("metodologia_usada")) else "não",
        "metodologia_nome": _text(evento.get("dinamica_ativa_id") or evento.get("metodologia_usada")),
        "ocorrencia_tipo": occ,
        "professor_id": user.get("id_clie"),
        "professor_nome": _text(user.get("nome_clie")),
        "turma_id": evento.get("turma_id"),
    }
    created = str(evento.get("status") or "").strip().lower() == "planejado" and not occ
    return {"events": _lesson_events(created=created, status=status, ocorrencia=occ), "payload": payload}


def _class_payload(body: dict, turma_id: int | None, *, active: bool) -> dict[str, Any]:
    return {
        "instituicao_id": _text(body.get("instituicao_id")),
        "turma_id": turma_id,
        "turma_nome": _text(body.get("turma_nome")),
        "school_turma_id": _text(body.get("turma_id") or body.get("school_turma_id")),
        "turno": _text(body.get("turma_turno") or body.get("turno")),
        "disciplina_nome": _text(body.get("disciplina_nome")),
        "professor_id": body.get("professor_id"),
        "professor_nome": _text(body.get("professor_nome")),
        "ativo": active,
    }


def _enrich_lesson(payload: dict[str, Any]) -> dict[str, Any]:
    """Completa turma e id da aula em segundo plano. Falha de leitura não impede o envio."""
    if payload.get("id_aula") and payload.get("turma_id"):
        return payload
    evento = payload.get("id_evento")
    if not evento:
        return payload
    try:
        from db import get_conn
        from psycopg2.extras import RealDictCursor

        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT a.id AS id_aula,
                           a.turma_nome,
                           t.id AS turma_id,
                           t.turno,
                           t.school_turma_id::text AS school_turma_id,
                           d.nome AS disciplina_nome
                      FROM public.inove_aulas_simples a
                      LEFT JOIN public.inove_turmas t
                        ON lower(btrim(t.nome)) = lower(btrim(a.turma_nome))
                      LEFT JOIN public.inove_disciplinas d ON d.id = a.disciplina_id
                     WHERE a.id_evento_agenda = %s
                     LIMIT 1
                    """,
                    (int(evento),),
                )
                row = cur.fetchone()
    except Exception as exc:
        _log(f"enriquecer aula: {exc}")
        return payload
    if not row:
        return payload
    filled = dict(payload)
    for field in ("id_aula", "turma_id", "turma_nome", "turno", "school_turma_id", "disciplina_nome"):
        if not filled.get(field) and row.get(field):
            filled[field] = row[field]
    return filled


def _load_deactivated(id_clie: int, turma_id: int) -> dict[str, Any]:
    from db import get_conn
    from psycopg2.extras import RealDictCursor

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT c.instituicao_b2b_id::text AS instituicao_id,
                       t.id AS turma_id,
                       t.nome AS turma_nome,
                       t.turno,
                       t.school_turma_id::text AS school_turma_id,
                       c.nome_clie AS professor_nome
                  FROM public.inove_turmas t
                  JOIN public.inove_cursos cu ON cu.id = t.curso_id
                  JOIN public.inove_periodos_letivos p ON p.id = cu.periodo_letivo_id
                  JOIN public.inove_instituicoes i ON i.id = p.instituicao_id
                  JOIN public.ctdi_clie c ON c.id_clie = i.id_clie
                 WHERE t.id = %s AND c.id_clie = %s
                """,
                (turma_id, id_clie),
            )
            row = cur.fetchone()
    if not row:
        return {}
    return {
        "instituicao_id": _text(row.get("instituicao_id")),
        "turma_id": row.get("turma_id"),
        "turma_nome": _text(row.get("turma_nome")),
        "school_turma_id": _text(row.get("school_turma_id")),
        "turno": _text(row.get("turno")),
        "professor_id": id_clie,
        "professor_nome": _text(row.get("professor_nome")),
        "ativo": False,
    }


def _lesson_events(*, created: bool, status: str, ocorrencia: str) -> list[str]:
    if status == "realizado":
        events = ["LESSON_COMPLETED"]
    elif created:
        events = ["LESSON_PLANNED"]
    else:
        events = ["LESSON_UPDATED"]
    if ocorrencia in ("substituicao", "interrompida"):
        events.append("LESSON_OCCURRENCE")
    return events


def _only_allowed(payload: dict[str, Any]) -> dict[str, Any]:
    allowed = {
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
    clean: dict[str, Any] = {}
    for key, value in payload.items():
        if key in _FORBIDDEN or key not in allowed or value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        clean[key] = value
    return clean


def _status(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("realizado", "concluido", "concluído"):
        return "realizado"
    if text in ("em_execucao", "em execução", "em_execução"):
        return "em_execucao"
    return "planejado"


def _occ(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("substituicao", "interrompida"):
        return text
    return ""


def _date_text(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    return text[:10] if len(text) >= 10 else ""


def _week(iso_day: str) -> str:
    if len(iso_day) < 10:
        return ""
    try:
        day = date.fromisoformat(iso_day[:10])
    except ValueError:
        return ""
    monday = day - timedelta(days=day.weekday())
    return monday.isoformat()


def _text(value: Any) -> str:
    return str(value or "").strip()


def _secret() -> str:
    return (os.getenv("CHAMELLEON_B2C_SHARED_SECRET") or "").strip()


def _log(message: str) -> None:
    print(f"[b2c->chamelleon] {message}", file=sys.stderr, flush=True)
