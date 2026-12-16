"""Webhooks de ingestão Gemba — recebe dados operacionais de micro-serviços satélites."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.core.gemba_webhook_auth import require_gemba_webhook_auth
from app.services.andon_triage_service import AndonTriageService
from app.services.gemba_ingestion_service import GembaIngestionService

webhook_bp = Blueprint("webhooks", __name__)
_INOVE_MAX_BODY = 32 * 1024


@webhook_bp.post("/gemba/rdo")
@require_gemba_webhook_auth
def ingest_rdo_webhook():
    """
    Recebe RDO finalizado do Diário de Obra (ou outro satélite compatível).

    Autenticação: X-Integration-Key, X-Gemba-Webhook-Key ou Authorization: Bearer <key>.
    Assinatura opcional: X-Gemba-Signature = HMAC-SHA256(corpo, chave compartilhada).

    O corpo JSON completo é persistido em ``GembaEvent.raw_payload``.
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON inválido."}), 400

    try:
        result = GembaIngestionService().ingest_rdo_event(payload)
        event = result.event
        return (
            jsonify(
                {
                    "status": "ok",
                    "event_id": str(event.id),
                    "tenant_id": str(event.tenant_id),
                    "source_app": event.source_app,
                    "event_type": event.event_type,
                    "event_date": event.event_date.isoformat(),
                    "andon_tickets_created": AndonTriageService.tickets_summary(
                        result.tickets
                    ),
                    "restrictions_created": len(result.restrictions),
                    "andon_restrictions_created": AndonTriageService.restrictions_summary(
                        result.restrictions
                    ),
                    "escalated_tickets_created": len(result.escalated_tickets),
                    "andon_escalated_tickets": AndonTriageService.tickets_summary(
                        result.escalated_tickets
                    ),
                }
            ),
            201,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        return jsonify({"error": "Erro ao persistir evento Gemba."}), 500


@webhook_bp.post("/inove4us")
def inove4us_webhook():
    """ACK do inove4us. Fora do login. O corpo não é ecoado no erro."""
    raw = request.get_data(cache=True) or b""
    if len(raw) > _INOVE_MAX_BODY:
        return jsonify({"error": "recusado"}), 413
    from app.services.inove_inbound_service import accept, shared_secret, verify_token

    if not shared_secret():
        return jsonify({"error": "recusado"}), 503
    header_event = (request.headers.get("X-Inove4us-Event-Type") or "").strip()
    try:
        claims = verify_token(_bearer_token())
        if header_event and header_event != str(claims.get("event_type") or ""):
            return jsonify({"error": "recusado"}), 401
        accept(claims)
    except FileExistsError:
        return jsonify({"error": "recusado"}), 409
    except Exception:
        return jsonify({"error": "recusado"}), 401
    return jsonify({"status": "ack"}), 200


inove4us_webhook._auth_gate = "webhook"


def _bearer_token() -> str:
    header = (request.headers.get("Authorization") or "").strip()
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return ""
