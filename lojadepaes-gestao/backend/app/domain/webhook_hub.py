"""Webhook do Hub (GESTAO-030): JWT HS256 com `GESTAO_HUB_SECRET`.

O mesmo contrato do `webhook_routes.py` do inove4us: token no `Authorization: Bearer`,
no `X-Hub-Signature` ou no corpo (`token`); segredo ausente é 503, token inválido é
401 e evento de negócio válido responde sempre 200. A verificação é HS256 com a
biblioteca padrão (a imagem de produção não carrega PyJWT).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time


class JwtInvalido(ValueError):
    """Token malformado, assinatura errada ou vencido."""


def _b64url(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _b64url_decode(parte: str) -> bytes:
    return base64.urlsafe_b64decode(parte + "=" * (-len(parte) % 4))


def assinar_hs256(payload: dict, secret: str) -> str:
    """Assina um JWT HS256. Uso interno e dos testes (o Hub assina do lado de lá)."""
    cabecalho = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    corpo = _b64url(json.dumps(payload).encode())
    assinatura = hmac.new(
        secret.encode("utf-8"), f"{cabecalho}.{corpo}".encode("ascii"), hashlib.sha256
    ).digest()
    return f"{cabecalho}.{corpo}.{_b64url(assinatura)}"


def verificar_hs256(token: str, secret: str) -> dict:
    """Confere assinatura e validade de um JWT HS256. Levanta `JwtInvalido`."""
    partes = (token or "").split(".")
    if len(partes) != 3 or not all(partes):
        raise JwtInvalido("token malformado")
    cabecalho_b64, corpo_b64, assinatura_b64 = partes
    try:
        cabecalho = json.loads(_b64url_decode(cabecalho_b64))
        payload = json.loads(_b64url_decode(corpo_b64))
        assinatura = _b64url_decode(assinatura_b64)
    except (ValueError, UnicodeDecodeError) as exc:
        raise JwtInvalido("token ilegível") from exc
    if not isinstance(cabecalho, dict) or cabecalho.get("alg") != "HS256":
        raise JwtInvalido("algoritmo inesperado")
    if not isinstance(payload, dict):
        raise JwtInvalido("payload inesperado")
    esperado = hmac.new(
        secret.encode("utf-8"),
        f"{cabecalho_b64}.{corpo_b64}".encode("ascii"),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(assinatura, esperado):
        raise JwtInvalido("assinatura não confere")
    expira = payload.get("exp")
    if expira is not None:
        try:
            if float(expira) <= time.time():
                raise JwtInvalido("token vencido")
        except (TypeError, ValueError) as exc:
            raise JwtInvalido("exp ilegível") from exc
    return payload
