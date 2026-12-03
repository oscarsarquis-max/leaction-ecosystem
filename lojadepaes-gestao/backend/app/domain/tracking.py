"""Funil do Recipes no Sponge do Hub (GESTAO-031).

Espelho do `/api/tracking/enviar` do inove4us: não guarda nada no Gestão,
enriquece IP/UA e repassa ao `POST /api/crm/tracking/receber` do Hub com
`sistema_origem = recipes`. Falha no Hub nunca quebra nada: quem chama recebe
204 do mesmo jeito.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
import uuid
from collections import deque

from app.core.config import Settings

log = logging.getLogger("gestao.tracking")

SISTEMA_ORIGEM = "recipes"
EVENTOS = {"pageview", "cadastro_concluir", "checkout_iniciar"}
HUB_PADRAO = "https://actionhub.com.br/hub-api"

_janelas: dict[str, deque[float]] = {}


def url_do_hub(settings: Settings) -> str:
    """URL do Sponge: completa por env, derivada da base do Hub, ou a pública."""
    if settings.hub_tracking_url.strip():
        return settings.hub_tracking_url.strip()
    base = settings.hub_api_url.strip() or HUB_PADRAO
    return f"{base.rstrip('/')}/api/crm/tracking/receber"


def dentro_do_limite(ip: str, maximo: int) -> bool:
    """Janela deslizante de 1 minuto por IP (em memória; é só freio de abuso)."""
    agora = time.monotonic()
    fila = _janelas.setdefault(ip, deque())
    while fila and agora - fila[0] > 60:
        fila.popleft()
    if len(fila) >= maximo:
        return False
    fila.append(agora)
    if len(_janelas) > 10_000:  # não cresce sem fim com IPs inventados
        _janelas.clear()
    return True


def evento_valido(id_sessao: str, tipo_evento: str) -> bool:
    if tipo_evento not in EVENTOS:
        return False
    try:
        uuid.UUID(str(id_sessao))
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def encaminhar(
    settings: Settings,
    *,
    id_sessao: str,
    tipo_evento: str,
    url_pagina: str,
    ip: str,
    user_agent: str,
    dados: dict | None,
) -> bool:
    """Repassa o evento ao Hub. Devolve `True` se o Hub aceitou. Nunca levanta."""
    corpo: dict[str, object] = {
        "sistema_origem": SISTEMA_ORIGEM,
        "id_sessao": id_sessao,
        "tipo_evento": tipo_evento,
        "url_pagina": (url_pagina or "/")[:2048],
        "ip_real": ip,
        "user_agent": (user_agent or "")[:4000],
        "tempo_gasto_segundos": 0,
    }
    if dados:
        corpo["dados"] = dados
    cabecalhos = {"Content-Type": "application/json"}
    if settings.crm_tracking_secret.strip():
        cabecalhos["x-crm-secret"] = settings.crm_tracking_secret.strip()
    pedido = urllib.request.Request(
        url_do_hub(settings),
        data=json.dumps(corpo).encode("utf-8"),
        headers=cabecalhos,
        method="POST",
    )
    try:
        with urllib.request.urlopen(pedido, timeout=4) as resposta:
            return resposta.status < 400
    except urllib.error.HTTPError as exc:
        log.warning("tracking: Hub respondeu %s para %s", exc.code, tipo_evento)
    except Exception:
        log.warning("tracking: Hub indisponível para %s", tipo_evento)
    return False
