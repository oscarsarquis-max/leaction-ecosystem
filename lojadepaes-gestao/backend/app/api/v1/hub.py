"""Webhook do Hub para o app `recipes` (GESTAO-030). Sem sessão: JWT HS256.

O Hub entrega os eventos do outbox aqui (`CONTRACT_ACTIVATED` troca o plano da
padaria). Idempotente por `idempotency_key`; depois de um JWT válido, evento de
negócio responde sempre 200 — como no inove4us.
"""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.deps import AppSettings, DbSession
from app.domain import assinatura
from app.domain.webhook_hub import JwtInvalido, verificar_hs256

router = APIRouter(tags=["hub"])
log = logging.getLogger("gestao.hub")


def _extrair_token(request: Request, corpo: dict) -> str:
    autorizacao = (request.headers.get("authorization") or "").strip()
    if autorizacao.lower().startswith("bearer "):
        return autorizacao[7:].strip()
    assinatura_header = (request.headers.get("x-hub-signature") or "").strip()
    if assinatura_header:
        return assinatura_header
    token = corpo.get("token")
    return str(token).strip() if token else ""


def _chave_idempotencia(request: Request, corpo: dict, decoded: dict, payload: dict) -> str:
    for candidato in (
        request.headers.get("x-hub-idempotency-key"),
        corpo.get("idempotency_key"),
        decoded.get("idempotency_key"),
    ):
        chave = str(candidato or "").strip()
        if chave:
            return chave[:256]
    order_id = str(payload.get("order_id") or "").strip()
    return f"order_{order_id}_activation"[:256] if order_id else ""


@router.post("/hub/webhook")
async def post_webhook(request: Request, db: DbSession, settings: AppSettings) -> JSONResponse:
    try:
        corpo = await request.json()
    except Exception:
        corpo = {}
    if not isinstance(corpo, dict):
        corpo = {}

    token = _extrair_token(request, corpo)
    if not token:
        return JSONResponse({"detail": "token ausente"}, status_code=401)
    if not settings.hub_secret:
        log.error("GESTAO_HUB_SECRET não configurado; webhook recusado")
        return JSONResponse({"detail": "webhook não configurado"}, status_code=503)
    try:
        decoded = verificar_hs256(token, settings.hub_secret)
    except JwtInvalido:
        return JSONResponse({"detail": "token inválido"}, status_code=401)

    event_type = str(decoded.get("event_type") or corpo.get("event_type") or "").strip()
    payload = decoded.get("payload") or corpo.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}

    chave = _chave_idempotencia(request, corpo, decoded, payload)
    if not assinatura.registrar_processado(db, chave, event_type):
        return JSONResponse(
            {"status": "received", "event_type": event_type, "idempotente": True},
            status_code=200,
        )
    try:
        if event_type == "CONTRACT_ACTIVATED":
            resultado = assinatura.aplicar_contract_activated(db, payload)
        else:
            log.info("webhook: evento ignorado: %s", event_type or "(vazio)")
            resultado = {"handled": False, "reason": "evento_ignorado"}
    except Exception:
        # Falha inesperada: libera a chave e devolve 500 para o Hub tentar de novo.
        db.rollback()
        assinatura.liberar_processado(db, chave)
        db.commit()
        raise
    return JSONResponse(
        {"status": "received", "event_type": event_type, "result": resultado},
        status_code=200,
    )
