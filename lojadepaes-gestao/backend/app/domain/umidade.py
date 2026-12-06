"""Umidade de referência (TACO) e o teor de água informado no ingrediente.

A sugestão nunca é gravada sozinha. O teor só entra na conta quando alguém aceita.
"""

from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.errors import ErroDeDominio
from app.domain.normalizacao import normalizar
from app.models.estoque import ReferenciaUmidade

_PARADAS = frozenset({"de", "da", "do", "das", "dos", "e", "com", "em", "para", "tipo", "a", "o"})
_PREPAROS = frozenset(
    {
        "cru",
        "crua",
        "cozido",
        "cozida",
        "assado",
        "assada",
        "frito",
        "frita",
        "grelhado",
        "grelhada",
        "refogado",
        "refogada",
        "integral",
        "desnatado",
        "desnatada",
        "semidesnatado",
        "semidesnatada",
        "po",
        "condensado",
        "achocolatado",
        "fermentado",
    }
)
_PREFERIDOS = frozenset({"cru", "crua", "integral"})
_PARTES = frozenset({"clara", "gema", "inteiro"})
_PCT = re.compile(r"\d+(?:\.\d+)?")


def _singular(palavra: str) -> str:
    if len(palavra) > 3 and palavra.endswith("oes"):
        return palavra[:-3] + "ao"
    if len(palavra) > 3 and palavra.endswith("s") and not palavra.endswith("ss"):
        return palavra[:-1]
    return palavra


def _significativas(texto: str) -> list[str]:
    palavras_do_texto = []
    for parte in normalizar(texto).split():
        if parte in _PARADAS:
            continue
        singular = _singular(parte)
        if singular in _PARADAS:
            continue
        palavras_do_texto.append(singular)
    return palavras_do_texto


def palavras(texto: str) -> frozenset[str]:
    """Palavras inteiras, sem acento, no singular, sem as partículas de nome."""
    return frozenset(_significativas(texto))


def texto_pct(valor: Decimal | None) -> str | None:
    if valor is None:
        return None
    return format(Decimal(valor).quantize(Decimal("0.01")), "f")


def ler_agua_pct(valor) -> Decimal | None:
    """Aceita string ou número com no máximo 2 casas. A 3ª casa é erro, nunca arredondamento."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        texto = ""
    elif isinstance(valor, Decimal):
        texto = format(valor, "f")
    elif isinstance(valor, int):
        texto = str(valor)
    elif isinstance(valor, float):
        texto = format(Decimal(str(valor)), "f")
    elif isinstance(valor, str):
        texto = valor.strip().replace(",", ".")
    else:
        texto = ""
    if not _PCT.fullmatch(texto):
        raise ErroDeDominio(
            "agua_pct_invalida",
            "Informe a água entre 0 e 100, com no máximo 2 casas.",
        )
    if "." in texto and len(texto.split(".")[1]) > 2:
        raise ErroDeDominio(
            "agua_pct_invalida",
            "Informe a água entre 0 e 100, com no máximo 2 casas.",
        )
    numero = Decimal(texto)
    if numero < 0 or numero > 100:
        raise ErroDeDominio(
            "agua_pct_invalida",
            "Informe a água entre 0 e 100, com no máximo 2 casas.",
        )
    return numero


def _chave(consulta: frozenset[str], item: ReferenciaUmidade) -> tuple | None:
    delas = palavras(item.descricao)
    comuns = len(consulta & delas)
    if comuns == 0:
        return None
    extras = delas - consulta
    prefere = 1 if not (consulta & _PREFERIDOS) and (delas & _PREFERIDOS) else 0
    significativas = _significativas(item.descricao)
    comeca = 1 if significativas and significativas[0] in consulta else 0
    inteiro = 1 if "inteiro" in delas and not (consulta & _PARTES) else 0
    return (comuns, prefere, comeca, inteiro, -len(extras & _PREPAROS), -len(extras), item.numero or 0)


def ordenar(consulta: str, itens: list[ReferenciaUmidade], limite: int = 8) -> list[ReferenciaUmidade]:
    palavras_consulta = palavras(consulta)
    if not palavras_consulta:
        return []
    ranqueados = []
    for item in itens:
        if item.umidade_pct is None:
            continue
        chave = _chave(palavras_consulta, item)
        if chave is None:
            continue
        ranqueados.append((chave, item))
    ranqueados.sort(key=lambda par: par[0], reverse=True)
    return [item for _chave_item, item in ranqueados[:limite]]


def buscar(db: Session, consulta: str, limite: int = 8) -> list[dict]:
    itens = list(db.scalars(select(ReferenciaUmidade)))
    return [_publico(item) for item in ordenar(consulta, itens, limite)]


def _publico(item: ReferenciaUmidade) -> dict:
    return {
        "numero": item.numero,
        "descricao": item.descricao,
        "umidade_pct": texto_pct(item.umidade_pct),
        "fonte": item.fonte,
    }


def sugerida(consulta: str, itens: list[ReferenciaUmidade]) -> dict | None:
    melhores = ordenar(consulta, itens, limite=1)
    if not melhores:
        return None
    primeira = melhores[0]
    return {
        "pct": texto_pct(primeira.umidade_pct),
        "fonte": primeira.fonte,
        "numero": primeira.numero,
        "descricao": primeira.descricao,
    }
