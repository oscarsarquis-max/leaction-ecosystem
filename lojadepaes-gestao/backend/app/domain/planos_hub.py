"""Catálogo de planos do Hub (GESTAO-036).

O criador do Hub é a fonte. Esta cópia fica 5 minutos na memória e a última
resposta boa fica num JSON no volume de dados — nunca no banco. Hub fora do
ar: serve essa cópia. Sem cópia nenhuma: `CatalogoIndisponivel`.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("gestao.catalogo")

_TRAVA = threading.Lock()
# caminho -> (monotonic da última busca boa, planos)
_MEMORIA: dict[str, tuple[float, list[dict]]] = {}


class CatalogoIndisponivel(Exception):
    """O Hub não respondeu e não há última cópia boa."""


def esquecer() -> None:
    """Limpa a memória. Os testes usam para ver o arquivo e o Hub de novo."""
    with _TRAVA:
        _MEMORIA.clear()


def mapear_catalogo(payload: dict) -> list[dict]:
    """A resposta pública do Hub, na ordem do criador (`display_order`)."""
    brutos = payload.get("plans") if isinstance(payload, dict) else None
    if not isinstance(brutos, list):
        return []
    preparados: list[tuple[tuple, dict]] = []
    for plano in brutos:
        if isinstance(plano, dict):
            preparados.append((_chave_de_ordem(plano), _mapear_plano(plano)))
    preparados.sort(key=lambda item: item[0])
    return [item[1] for item in preparados]


def listar_planos(settings=None) -> list[dict]:
    """A lista pública. Cache de 5 minutos; senão o Hub; senão a última cópia."""
    ajustes = settings or get_settings()
    caminho = ajustes.catalogo_cache_path or ""
    prazo = max(1, int(ajustes.catalogo_cache_segundos or 300))
    agora = time.monotonic()
    with _TRAVA:
        entrada = _MEMORIA.get(caminho)
        if entrada is not None and agora - entrada[0] < prazo:
            return _copiar(entrada[1])
    planos = _buscar(ajustes)
    if planos is None:
        copia = _ler(caminho)
        if not copia:
            raise CatalogoIndisponivel()
        with _TRAVA:
            _MEMORIA[caminho] = (agora, copia)
        return _copiar(copia)
    _gravar(caminho, planos)
    with _TRAVA:
        _MEMORIA[caminho] = (agora, planos)
    return _copiar(planos)


def plano_por_sku(sku: str, settings=None) -> dict | None:
    alvo = (sku or "").strip().upper()
    if not alvo:
        return None
    for plano in listar_planos(settings):
        if str(plano.get("sku") or "").strip().upper() == alvo:
            return plano
    return None


def ids_publicados(settings=None) -> set[str]:
    return {
        str(plano.get("id") or "").strip().lower()
        for plano in listar_planos(settings)
        if str(plano.get("id") or "").strip()
    }


def nivel_do_sku(sku: str, settings=None) -> str | None:
    plano = plano_por_sku(sku, settings)
    if plano is None:
        return None
    nivel = str(plano.get("id") or "").strip().lower()
    return nivel or None


def limites_publicados(nivel: str, settings=None) -> dict[str, int | None]:
    """Limites do nível. Se o nível sumiu do catálogo, vale o Gratuito publicado."""
    alvo = (nivel or "").strip().lower()
    planos = listar_planos(settings)
    escolhido = _por_id(planos, alvo) or _por_id(planos, "gratuito")
    if escolhido is None:
        raise CatalogoIndisponivel()
    return {
        "receitas": escolhido.get("receitas"),
        "usuarios": escolhido.get("usuarios"),
        "unidades": escolhido.get("unidades"),
    }


def _por_id(planos: list[dict], nivel: str) -> dict | None:
    for plano in planos:
        if str(plano.get("id") or "").strip().lower() == nivel:
            return plano
    return None


def _mapear_plano(plano: dict) -> dict:
    meta = plano.get("meta_json") if isinstance(plano.get("meta_json"), dict) else {}
    direitos = _direitos(plano, meta)
    recomendado = bool(_campo(plano, meta, "recommended"))
    texto = _campo(plano, meta, "destaque_texto")
    destaque = texto.strip() if recomendado and isinstance(texto, str) and texto.strip() else None
    recursos = plano.get("features")
    if not isinstance(recursos, list):
        recursos = meta.get("features") if isinstance(meta.get("features"), list) else []
    return {
        "id": _id_do_plano(plano, direitos),
        "sku": str(plano.get("sku") or "").strip(),
        "nome": str(plano.get("name") or plano.get("nome") or "").strip(),
        "preco": _preco(_campo(plano, meta, "price")),
        "receitas": _inteiro_ou_nulo(direitos.get("receitas")),
        "usuarios": _inteiro_ou_nulo(direitos.get("usuarios")),
        "unidades": _inteiro_ou_nulo(direitos.get("unidades")),
        "itens": [str(item) for item in recursos],
        "destaque": destaque,
        "vendavel": _vendavel(plano, meta),
        "permite_mensal_avulso": bool(_campo(plano, meta, "permite_mensal_avulso")),
        "permite_recorrencia": bool(_campo(plano, meta, "permite_recorrencia")),
    }


def _direitos(plano: dict, meta: dict) -> dict:
    for origem in (
        plano.get("direitos"),
        meta.get("direitos"),
        plano.get("entitlements"),
        meta.get("entitlements"),
    ):
        if isinstance(origem, dict):
            return origem
    return {}


def _campo(plano: dict, meta: dict, chave: str):
    if chave in plano and plano[chave] is not None:
        return plano[chave]
    return meta.get(chave)


def _id_do_plano(plano: dict, direitos: dict) -> str:
    nivel = str(direitos.get("nivel") or "").strip().lower()
    if nivel:
        return nivel
    sku = str(plano.get("sku") or "").strip()
    for prefixo in ("RECIPO_", "RECIPES_"):
        if sku.upper().startswith(prefixo):
            sku = sku[len(prefixo):]
            break
    return sku.strip().lower()


def _vendavel(plano: dict, meta: dict) -> bool:
    # No Hub, ausência de `vendavel` significa à venda (`!== false`).
    if "vendavel" in plano and plano["vendavel"] is not None:
        return bool(plano["vendavel"])
    if "vendavel" in meta:
        return bool(meta["vendavel"])
    return True


def _chave_de_ordem(plano: dict) -> tuple:
    meta = plano.get("meta_json") if isinstance(plano.get("meta_json"), dict) else {}
    ordem = _numero_ou_nulo(_campo(plano, meta, "display_order"))
    if ordem is None:
        ordem = _numero_ou_nulo(_campo(plano, meta, "ordem_exibicao"))
    if ordem is None:
        return (1, 0.0)
    return (0, float(ordem))


def _numero_ou_nulo(valor):
    if valor is None or valor == "" or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return valor
    if isinstance(valor, str):
        try:
            return float(valor)
        except ValueError:
            return None
    return None


def _inteiro_ou_nulo(valor) -> int | None:
    numero = _numero_ou_nulo(valor)
    if numero is None:
        return None
    return int(numero)


def _preco(valor):
    numero = _numero_ou_nulo(valor)
    if numero is None:
        return 0
    valor_float = float(numero)
    if valor_float.is_integer():
        return int(valor_float)
    return valor_float


def _copiar(planos: list[dict]) -> list[dict]:
    return [dict(plano, itens=list(plano.get("itens") or [])) for plano in planos]


def _buscar(settings) -> list[dict] | None:
    base = (settings.hub_api_url or "").strip().rstrip("/")
    if not base:
        return None
    pedido = urllib.request.Request(
        f"{base}/v1/catalog/recipo",
        headers={"Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=8) as resposta:
            status = getattr(resposta, "status", 200)
            bruto = resposta.read()
    except urllib.error.HTTPError as exc:
        log.warning("catálogo: Hub respondeu %s", exc.code)
        return None
    except urllib.error.URLError:
        log.warning("catálogo: Hub fora do ar")
        return None
    if status != 200:
        log.warning("catálogo: Hub status %s", status)
        return None
    try:
        payload = json.loads(bruto.decode() or "{}")
    except json.JSONDecodeError:
        log.warning("catálogo: Hub respondeu sem JSON")
        return None
    if not isinstance(payload, dict):
        return None
    return mapear_catalogo(payload)


def _gravar(caminho: str, planos: list[dict]) -> None:
    if not caminho:
        return
    destino = Path(caminho)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_suffix(destino.suffix + ".tmp")
        temporario.write_text(
            json.dumps({"planos": planos}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(temporario, destino)
    except OSError:
        log.warning("catálogo: não gravei a última cópia")


def _ler(caminho: str) -> list[dict] | None:
    if not caminho:
        return None
    try:
        bruto = Path(caminho).read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        payload = json.loads(bruto)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict) and isinstance(payload.get("planos"), list):
        return [item for item in payload["planos"] if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return None
