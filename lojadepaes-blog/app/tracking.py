"""Rastro do LePain para o Sponge. Sempre responde 204; o Hub fora do ar não quebra a página."""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque

log = logging.getLogger("lepain.tracking")

SISTEMA_ORIGEM = "lepain"
EVENTOS = {
    "pageview",
    "rn_quero",
    "enquete_votar",
    "compartilhar",
    "cta_loja",
    "cta_recipes",
    "cta_central",
    "cta_parceiro",
    "cta_whatsapp",
    "cta_instagram",
    "cta_externo",
}
CAMPOS = ("rotulo", "secao", "item")
HUB_PADRAO = "https://actionhub.com.br/hub-api/api/crm/tracking/receber"
MAX_POR_MINUTO = 120

_janelas: dict[str, deque[float]] = {}


def url_do_hub() -> str:
    explicita = os.environ.get("LEPAIN_HUB_TRACKING_URL", "").strip()
    return explicita or HUB_PADRAO


def segredo() -> str:
    return os.environ.get("CRM_TRACKING_SECRET", "").strip()


def dentro_do_limite(ip: str, maximo: int = MAX_POR_MINUTO) -> bool:
    agora = time.monotonic()
    fila = _janelas.setdefault(ip, deque())
    while fila and agora - fila[0] > 60:
        fila.popleft()
    if len(fila) >= maximo:
        return False
    fila.append(agora)
    if len(_janelas) > 10_000:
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


def rotulo_curto(value: object) -> str | None:
    text = re.sub(r"\s+", " ", str(value or "")).strip()[:60]
    if not text or "@" in text or len(re.sub(r"\D", "", text)) >= 10:
        return None
    return text


_SENSIVEIS_URL = {"token", "key", "secret", "password", "senha", "email", "cpf", "access_key"}
_AMBIENTES = {
    "production": "producao",
    "prod": "producao",
    "producao": "producao",
    "staging": "homologacao",
    "homolog": "homologacao",
    "homologacao": "homologacao",
    "development": "desenvolvimento",
    "dev": "desenvolvimento",
    "desenvolvimento": "desenvolvimento",
    "test": "teste",
    "teste": "teste",
}


def ambiente() -> str:
    """Variável do próprio sistema. Sem valor, produção: o contêiner público não marca teste."""
    bruto = os.environ.get("LEPAIN_ENV", "").strip().lower()
    return _AMBIENTES.get(bruto, "producao")


def sanitizar_url_rastreio(valor: object) -> str:
    texto = str(valor or "")
    if not texto:
        return ""
    base, _, fragmento = texto.partition("#")
    if "@" in fragmento:
        fragmento = ""
    if "?" not in base:
        return (base + (f"#{fragmento}" if fragmento else ""))[:2048]
    caminho, _, query = base.partition("?")
    mantidos: list[str] = []
    for parte in query.split("&"):
        if not parte:
            continue
        bruto_chave, sep, bruto_valor = parte.partition("=")
        chave = bruto_chave
        valor_q = bruto_valor if sep else ""
        try:
            chave = urllib.parse.unquote(bruto_chave)
        except Exception:
            pass
        try:
            valor_q = urllib.parse.unquote_plus(bruto_valor if sep else "")
        except Exception:
            pass
        if chave.lower() in _SENSIVEIS_URL or "@" in valor_q:
            continue
        mantidos.append(parte)
    consulta = f"?{'&'.join(mantidos)}" if mantidos else ""
    sufixo = f"#{fragmento}" if fragmento else ""
    return f"{caminho}{consulta}{sufixo}"[:2048]


def utm_limpo(valor: object) -> dict[str, str]:
    origem = valor if isinstance(valor, dict) else {}
    limpo: dict[str, str] = {}
    for campo in ("source", "medium", "campaign", "content", "term"):
        texto = str(origem.get(campo) or "")
        limpo[campo] = "" if "@" in texto else texto
    return limpo


def ler_qa(valor: object) -> bool:
    return valor is True or valor == 1 or valor == "1" or valor == "true"


def campos_origem(payload: dict) -> dict[str, object]:
    """Só as chaves que o navegador declarou. Cliente antigo não vira direto falso."""
    bloco: dict[str, object] = {}
    if "utm" in payload:
        bloco["utm"] = utm_limpo(payload.get("utm"))
    if "referrer_url" in payload:
        bloco["referrer_url"] = sanitizar_url_rastreio(payload.get("referrer_url"))
    if "landing_page" in payload:
        bloco["landing_page"] = sanitizar_url_rastreio(payload.get("landing_page"))
    return bloco


def dados_limpos(dados: object) -> dict | None:
    if not isinstance(dados, dict):
        return None
    limpos: dict[str, str] = {}
    for key in CAMPOS:
        if key not in dados:
            continue
        item = rotulo_curto(dados[key])
        if item:
            limpos[key] = item
    return limpos or None


def encaminhar(
    *,
    id_sessao: str,
    tipo_evento: str,
    url_pagina: str,
    ip: str,
    user_agent: str,
    dados: dict | None,
    origem: dict | None = None,
    qa: bool = False,
) -> bool:
    corpo: dict[str, object] = {
        "sistema_origem": SISTEMA_ORIGEM,
        "id_sessao": id_sessao,
        "tipo_evento": tipo_evento,
        "url_pagina": (url_pagina or "/")[:2048],
        "ip_real": ip,
        "user_agent": (user_agent or "")[:4000],
        "tempo_gasto_segundos": 0,
        "environment": ambiente(),
    }
    if origem:
        corpo.update(origem)
    if qa:
        corpo["qa"] = True
    if dados:
        corpo["dados"] = dados
    cabecalhos = {"Content-Type": "application/json"}
    secreto = segredo()
    if secreto:
        cabecalhos["x-crm-secret"] = secreto
    pedido = urllib.request.Request(
        url_do_hub(),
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
