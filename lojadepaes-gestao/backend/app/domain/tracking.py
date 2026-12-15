"""Funil do Recipes no Sponge do Hub (GESTAO-031).

Espelho do `/api/tracking/enviar` do inove4us: não guarda nada no Gestão,
enriquece IP/UA e repassa ao `POST /api/crm/tracking/receber` do Hub com
`sistema_origem = recipes`. Falha no Hub nunca quebra nada: quem chama recebe
204 do mesmo jeito.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque

from app.core.config import Settings

log = logging.getLogger("gestao.tracking")

SISTEMA_ORIGEM = "recipes"
SISTEMA_CENTRAL = "centraldopadeiro"
EVENTOS = {
    "pageview",
    "cadastro_concluir",
    "checkout_iniciar",
    "tela_hoje",
    "tela_entradas",
    "tela_ingredientes",
    "tela_produtos",
    "tela_receitas",
    "tela_producao",
    "tela_custos",
    "tela_ficha",
    "ficha_imprimir",
    "tela_plano",
    "tela_configuracoes",
    "receita_salvar",
    "entrada_lancar",
    "produto_criar",
    "producao_programar",
    "gigio_sugerir",
    "tela_itens",
    "tela_clientes",
    "tela_fornecedores",
    "kit_salvar",
    "cliente_salvar",
    "fornecedor_salvar",
}
EVENTOS_CENTRAL = {
    "pageview",
    "cta_recipes",
    "cta_loja",
    "cta_lepain",
    "cta_parceiro",
    "cta_whatsapp",
    "cta_instagram",
    "cta_externo",
    "gigio_abrir",
    "gigio_perguntar",
}
CAMPOS_CENTRAL = ("rotulo", "secao", "pergunta")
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


def _sessao_uuid(id_sessao: str) -> bool:
    try:
        uuid.UUID(str(id_sessao))
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def evento_valido(id_sessao: str, tipo_evento: str) -> bool:
    if tipo_evento not in EVENTOS:
        return False
    return _sessao_uuid(id_sessao)


def evento_central_valido(id_sessao: str, tipo_evento: str) -> bool:
    if tipo_evento not in EVENTOS_CENTRAL:
        return False
    return _sessao_uuid(id_sessao)


def rotulo_curto(value: object) -> str | None:
    """Até 60 caracteres. E-mail ou 10+ dígitos não seguem."""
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


def ambiente_de(valor: str) -> str:
    """GESTAO_ENV. A imagem de produção define production, que vira producao."""
    return _AMBIENTES.get((valor or "").strip().lower(), "producao")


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


def dados_central(dados: object) -> dict | None:
    if not isinstance(dados, dict):
        return None
    limpos: dict[str, str] = {}
    for key in CAMPOS_CENTRAL:
        if key not in dados:
            continue
        item = rotulo_curto(dados[key])
        if item:
            limpos[key] = item
    return limpos or None


def encaminhar(
    settings: Settings,
    *,
    id_sessao: str,
    tipo_evento: str,
    url_pagina: str,
    ip: str,
    user_agent: str,
    dados: dict | None,
    sistema: str = SISTEMA_ORIGEM,
    instituicao_id: str | None = None,
    instituicao_nome: str | None = None,
    id_usuario: str | None = None,
    origem: dict | None = None,
    qa: bool = False,
) -> bool:
    """Repassa o evento ao Hub. Devolve `True` se o Hub aceitou. Nunca levanta.

    `id_usuario` é o UUID da pessoa ou a referência de sistema (`sistema:snapshot`).
    O nome e o e-mail da pessoa não entram.
    """
    corpo: dict[str, object] = {
        "sistema_origem": sistema,
        "id_sessao": id_sessao,
        "tipo_evento": tipo_evento,
        "url_pagina": (url_pagina or "/")[:2048],
        "ip_real": ip,
        "user_agent": (user_agent or "")[:4000],
        "tempo_gasto_segundos": 0,
        "environment": ambiente_de(settings.env),
    }
    if origem:
        corpo.update(origem)
    if qa:
        corpo["qa"] = True
    if id_usuario:
        corpo["id_usuario"] = str(id_usuario)[:80]
    if instituicao_id:
        corpo["instituicao_id"] = str(instituicao_id)
    if instituicao_nome:
        corpo["instituicao_nome"] = str(instituicao_nome)[:160]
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
