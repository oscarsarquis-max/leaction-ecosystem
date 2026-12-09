"""Cliente AWS Bedrock (Claude) — Chamelleon."""

from __future__ import annotations

import json
import logging
import os
import time

import boto3
from botocore.config import Config

logger = logging.getLogger(__name__)

# Claude Sonnet 4.6 via inference profile AWS Bedrock.
BEDROCK_MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6"
)
BEDROCK_REGION = os.getenv("BEDROCK_REGION") or os.getenv("AWS_REGION", "us-east-1")


def _bedrock_ssl_verify_enabled() -> bool:
    return os.getenv("BEDROCK_SSL_VERIFY", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def _read_timeout_for_tokens(max_tokens: int) -> int:
    if max_tokens >= 16000:
        return 240
    if max_tokens >= 8000:
        return 180
    if max_tokens >= 4000:
        return 120
    return 45


def get_bedrock_client(*, read_timeout: int = 45):
    """Instancia o cliente Bedrock Runtime com credenciais do ambiente."""
    verify = _bedrock_ssl_verify_enabled()
    if not verify:
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    config = Config(
        connect_timeout=8,
        read_timeout=read_timeout,
        retries={"max_attempts": 2},
    )

    kwargs: dict = {
        "service_name": "bedrock-runtime",
        "region_name": BEDROCK_REGION,
        "config": config,
        "verify": verify,
    }

    access_key = os.getenv("AWS_ACCESS_KEY_ID")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")

    if access_key and secret_key:
        kwargs["aws_access_key_id"] = access_key
        kwargs["aws_secret_access_key"] = secret_key

    return boto3.client(**kwargs)


def invoke_claude_with_meta(
    prompt: str = "",
    max_tokens: int = 1000,
    *,
    system: str | None = None,
    temperature: float = 0.5,
    messages: list[dict] | None = None,
) -> dict:
    """Invoca o Claude e devolve o texto junto com tokens, latência e modelo.

    `messages` (lista de {"role", "content"}) substitui o `prompt` único
    quando informado. Chamadas que passam só `prompt` continuam iguais.
    """
    read_timeout = _read_timeout_for_tokens(max_tokens)
    client = get_bedrock_client(read_timeout=read_timeout)

    if messages:
        payload_messages = [
            {"role": str(msg.get("role") or "user"), "content": str(msg.get("content") or "")}
            for msg in messages
            if str(msg.get("content") or "").strip()
        ]
    else:
        payload_messages = [{"role": "user", "content": prompt}]

    body_obj: dict = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": payload_messages,
    }
    if system:
        body_obj["system"] = system

    body = json.dumps(body_obj)
    started = time.perf_counter()

    try:
        response = client.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=body,
        )
    except Exception as exc:
        logger.exception("Falha ao invocar Bedrock (%s): %s", BEDROCK_REGION, exc)
        raise RuntimeError(
            f"Falha na comunicação com AWS Bedrock ({BEDROCK_REGION}): {exc}"
        ) from exc

    payload = json.loads(response["body"].read())
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    return {
        "text": str(payload["content"][0]["text"]).strip(),
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "model_id": BEDROCK_MODEL_ID,
    }


def invoke_claude(
    prompt: str = "",
    max_tokens: int = 1000,
    *,
    system: str | None = None,
    temperature: float = 0.5,
    messages: list[dict] | None = None,
) -> str:
    """Invoca o Claude via Bedrock e retorna o texto da resposta."""
    return invoke_claude_with_meta(
        prompt,
        max_tokens,
        system=system,
        temperature=temperature,
        messages=messages,
    )["text"]
