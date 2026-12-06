"""Hidratação da receita, em Decimal até o único arredondamento do percentual.

Preparo da casa entra pela composição. Água entra inteira. Farinha entra com água zero.
Os demais entram pelo teor informado. Linha fora de grama não entra na conta.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

_ZERO = Decimal(0)
_CEM = Decimal(100)
_DECIMO = Decimal("0.1")
_FATOR = {"g": Decimal(1), "kg": Decimal(1000)}
_AVISO_UNIDADE = "linha em ml/un com água cadastrada não entra na hidratação; use g"
_AVISO_PREPARO = "linha fora de g dentro de preparo usado"


@dataclass
class Ponto:
    nome: str
    quantidade: Decimal
    unidade: str
    funcao: str = "massa"
    produto_id: str | None = None
    eh_agua: bool = False
    eh_farinha: bool = False
    agua_pct: Decimal | None = None


@dataclass
class Resultado:
    farinha: Decimal = _ZERO
    agua: Decimal = _ZERO
    so_agua: Decimal = _ZERO
    origens: list[dict] = field(default_factory=list)
    avisos: list[dict] = field(default_factory=list)


def gramas_de(quantidade: Decimal, unidade: str) -> Decimal | None:
    fator = _FATOR.get(str(unidade or "g"))
    if fator is None:
        return None
    return quantidade * fator


def percentual(agua: Decimal, farinha: Decimal) -> Decimal | None:
    if farinha <= 0:
        return None
    return (agua / farinha * _CEM).quantize(_DECIMO, rounding=ROUND_HALF_UP)


def calcular(produto_id: str, linhas: list[Ponto], resolver, visitando: set[str] | None = None) -> Resultado:
    visitando = set() if visitando is None else set(visitando)
    if produto_id in visitando:
        return Resultado()
    visitando.add(produto_id)
    try:
        return _das_linhas(produto_id, linhas, resolver, visitando, dentro=False)
    finally:
        visitando.discard(produto_id)


def _das_linhas(produto_id: str, linhas: list[Ponto], resolver, visitando: set[str], dentro: bool) -> Resultado:
    resultado = Resultado()
    massa_resto = _ZERO
    inoculos: list[tuple[str, Decimal]] = []
    for linha in linhas:
        gramas = gramas_de(linha.quantidade, linha.unidade)
        if gramas is None:
            _aviso_fora(resultado, linha, dentro)
            continue
        proprio = linha.funcao == "inoculo" and linha.produto_id == produto_id
        if proprio:
            inoculos.append((linha.nome, gramas))
            continue
        massa_resto += gramas
        if linha.produto_id:
            parte = _do_preparo(linha.produto_id, gramas, resolver, visitando)
            resultado.avisos.extend(parte.avisos)
            resultado.farinha += parte.farinha
            resultado.agua += parte.agua
            resultado.so_agua += parte.so_agua
            if not dentro:
                resultado.origens.append(_origem(linha.nome, parte.agua, "preparo"))
            continue
        agua_linha, so_linha, tipo = _direta(linha, gramas)
        if linha.eh_farinha and not linha.eh_agua:
            resultado.farinha += gramas
        resultado.agua += agua_linha
        resultado.so_agua += so_linha
        if not dentro:
            resultado.origens.append(_origem(linha.nome, agua_linha, tipo))
    if massa_resto > 0:
        farinha_resto = resultado.farinha
        agua_resto = resultado.agua
        so_resto = resultado.so_agua
        for nome, q_inoculo in inoculos:
            agua_inoculo = q_inoculo * agua_resto / massa_resto
            resultado.farinha += q_inoculo * farinha_resto / massa_resto
            resultado.so_agua += q_inoculo * so_resto / massa_resto
            resultado.agua += agua_inoculo
            if not dentro:
                resultado.origens.append(_origem(nome, agua_inoculo, "inoculo"))
    elif not dentro:
        for nome, _qtd in inoculos:
            resultado.origens.append(_origem(nome, _ZERO, "inoculo"))
    return resultado


def _aviso_fora(resultado: Resultado, linha: Ponto, dentro: bool) -> None:
    if dentro or linha.produto_id:
        resultado.avisos.append({"codigo": "preparo_unidade_fora", "mensagem": _AVISO_PREPARO})
        return
    if linha.agua_pct is not None:
        resultado.avisos.append({"codigo": "agua_unidade_fora", "mensagem": _AVISO_UNIDADE})


def _direta(linha: Ponto, gramas: Decimal) -> tuple[Decimal, Decimal, str]:
    if linha.eh_agua:
        return gramas, gramas, "agua"
    if linha.eh_farinha:
        return _ZERO, _ZERO, "ingrediente"
    if linha.agua_pct is not None:
        return gramas * linha.agua_pct / Decimal(100), _ZERO, "ingrediente"
    return _ZERO, _ZERO, "ingrediente"


def _do_preparo(produto_id: str, peso_g: Decimal, resolver, visitando: set[str]) -> Resultado:
    if peso_g <= 0 or produto_id in visitando:
        return Resultado()
    linhas = resolver(produto_id) or []
    if not linhas:
        return Resultado()
    visitando.add(produto_id)
    try:
        interno = _das_linhas(produto_id, linhas, resolver, visitando, dentro=True)
    finally:
        visitando.discard(produto_id)
    massa = _ZERO
    for linha in linhas:
        gramas = gramas_de(linha.quantidade, linha.unidade)
        if gramas is not None:
            massa += gramas
    if massa <= 0:
        return Resultado(avisos=interno.avisos)
    fator = peso_g / massa
    return Resultado(
        farinha=interno.farinha * fator,
        agua=interno.agua * fator,
        so_agua=interno.so_agua * fator,
        avisos=interno.avisos,
    )


def _origem(nome: str, agua: Decimal, tipo: str) -> dict:
    return {"nome": nome, "agua_g": agua, "tipo": tipo}
