"""Retrato só de leitura dos números que já existem. Boulangerie e demo, separadas.

O comparar ignora a contagem da tabela nova `organizacao_funcoes`: ela nasce vazia
nesta publicação e é a única diferença de contagem permitida.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.escopo import ativar_escopo
from app.domain.custos_preco import visao as visao_preco
from app.domain.demo import contagens_da_organizacao
from app.domain.estoque import hoje_em
from app.domain.ficha import numeros_publicados
from app.domain.hoje_painel import indicadores
from app.domain.producao import resumo_hoje
from app.loja_reader.demanda import consultar_demanda
from app.models.organizacao import Organizacao
from app.models.producao import Fornada, OrdemProducao
from app.models.produtos import Produto

ORGS = ("boulangerie", "demo")
TABELAS_CLI = (
    "organizacoes",
    "produtos",
    "receitas",
    "receita_linhas",
    "gigio_sugestao",
    "padrao_padaria",
    "ingredientes",
)
CAMPOS_PRODUTO = (
    "produto_id",
    "nome",
    "custo_variavel",
    "custo_parcial",
    "rateio",
    "custo_total",
    "regra",
    "regra_origem",
    "preco_sugerido",
    "loja",
    "preco_manual",
    "preco_proprio",
)


def contagens_tabelas(db: Session) -> dict[str, int]:
    """A mesma leitura de `scripts/contagens-gestao.sh`: uma linha por tabela pública."""
    nomes = db.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
            "ORDER BY 1"
        )
    ).scalars()
    saida = {}
    for nome in nomes:
        saida[nome] = int(db.execute(text(f'SELECT count(*) FROM "{nome}"')).scalar_one())
    return saida


def contagens_cli(db: Session) -> dict[str, int]:
    """As mesmas tabelas de `cli._contagens`."""
    return {
        tabela: int(db.execute(text(f"SELECT count(*) FROM {tabela}")).scalar_one())
        for tabela in TABELAS_CLI
    }


def _producao(db: Session) -> dict:
    ordens = list(db.scalars(select(OrdemProducao).where(OrdemProducao.situacao != "cancelada")))
    comandas = [ordem for ordem in ordens if ordem.comanda_numero is not None]
    fornadas = list(db.scalars(select(Fornada)))
    return {
        "ordens_qtd": len(ordens),
        "ordens_unidades": int(sum(ordem.unidades for ordem in ordens)),
        "fornadas_qtd": len(fornadas),
        "comandas_qtd": len(comandas),
        "comandas_unidades": int(sum(ordem.unidades for ordem in comandas)),
    }


def _hoje(db: Session, loja: Session | None, org: Organizacao, hoje, settings) -> dict:
    painel = resumo_hoje(db, hoje)
    corpo = {
        "indicadores": indicadores(db, hoje),
        "producao_hoje": [
            {"fornada_id": item["fornada_id"], "unidades": item["unidades"], "ordens": item["ordens"]}
            for item in sorted(painel, key=lambda item: item["fornada_id"])
        ],
        "leitura_loja": True,
        "paes_loja": 0,
        "demanda_quantidade": 0,
        "demanda_linhas": 0,
    }
    if not org.fonte_loja:
        return corpo
    if loja is None:
        corpo["leitura_loja"] = False
        corpo["paes_loja"] = None
        corpo["demanda_quantidade"] = None
        corpo["demanda_linhas"] = None
        return corpo
    horizonte = min(settings.horizonte_dias_padrao, settings.horizonte_dias_maximo)
    ate = hoje + timedelta(days=horizonte - 1)
    try:
        linhas = consultar_demanda(loja, de=hoje, ate=ate, fuso=settings.bakery_timezone)
    except SQLAlchemyError:
        loja.rollback()
        corpo["leitura_loja"] = False
        corpo["paes_loja"] = None
        corpo["demanda_quantidade"] = None
        corpo["demanda_linhas"] = None
        return corpo
    corpo["paes_loja"] = int(sum(linha.paes_fisicos for linha in linhas))
    corpo["demanda_quantidade"] = int(sum(linha.quantidade for linha in linhas))
    corpo["demanda_linhas"] = len(linhas)
    return corpo


def _receitas(db: Session) -> list[dict]:
    produtos = db.scalars(
        select(Produto)
        .where(Produto.ativo.is_(True), Produto.modalidade == "produzido")
        .order_by(Produto.nome)
    )
    saida = []
    for produto in produtos:
        numeros = numeros_publicados(db, produto)
        if numeros is None:
            continue
        hid = numeros.get("hidratacao") or {}
        saida.append(
            {
                "produto_id": numeros["produto_id"],
                "nome": numeros["produto"],
                "versao": numeros["versao"],
                "total_massa_g": numeros["massa_total_g"],
                "custo_ingredientes": numeros["custo_ingredientes"],
                "custo_parcial": numeros["custo_parcial"],
                "linhas": [
                    {
                        "ingrediente": linha["ingrediente"],
                        "quantidade": linha["quantidade"],
                        "unidade": linha["unidade"],
                        "percentual_padeiro": linha["percentual_padeiro"],
                        "custo": linha["custo"],
                    }
                    for linha in numeros["linhas"]
                ],
                "hidratacao_percentual": hid.get("percentual"),
                "hidratacao_so_agua": hid.get("percentual_so_agua"),
                "perdas": numeros["perdas"],
                "peso_final_g": numeros["peso_final_g"],
                "unidades": numeros["unidades"],
                "peso_unidade_g": numeros["peso_unidade_g"],
                "rendimento_quantidade": numeros["rendimento_quantidade"],
                "rendimento_unidade": numeros["rendimento_unidade"],
            }
        )
    saida.sort(key=lambda item: item["produto_id"])
    return saida


def _texto_exato(valor: Decimal | None) -> str | None:
    if valor is None:
        return None
    texto = format(valor, "f")
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def _org(db: Session, loja: Session | None, org: Organizacao, hoje, settings) -> dict:
    ativar_escopo(db, org.id)
    exatos: dict = {}
    vista = visao_preco(db, org.id, loja, fonte_loja=bool(org.fonte_loja), guardar=exatos)
    produtos = []
    for linha in vista["produtos"]:
        item = {campo: linha.get(campo) for campo in CAMPOS_PRODUTO}
        item["loja"] = sorted(
            item["loja"] or [],
            key=lambda preco: (preco.get("variante") or "", preco.get("unidades") or 0),
        )
        cru = exatos.get(linha["produto_id"], {})
        item["custo_variavel_exato"] = _texto_exato(cru.get("custo_variavel"))
        item["custo_total_exato"] = _texto_exato(cru.get("custo_total"))
        produtos.append(item)
    produtos.sort(key=lambda item: item["produto_id"])
    return {
        "parametros": {
            "custo_fixo_total": vista["parametros"]["custo_fixo_total"],
            "custo_fixo_por_kg": vista["parametros"]["custo_fixo_por_kg"],
        },
        "produtos": produtos,
        "receitas": _receitas(db),
        "hoje": _hoje(db, loja, org, hoje, settings),
        "producao": _producao(db),
        "contagens": contagens_da_organizacao(db, org.nome_curto),
    }


def montar(db: Session, loja: Session | None) -> dict:
    settings = get_settings()
    hoje = hoje_em(settings.bakery_timezone)
    corpo = {
        "organizacoes": {},
        "contagens": contagens_tabelas(db),
        "contagens_cli": contagens_cli(db),
    }
    for nome in ORGS:
        org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == nome))
        if org is None:
            continue
        corpo["organizacoes"][nome] = _org(db, loja, org, hoje, settings)
    return _jsonavel(corpo)


def _jsonavel(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, dict):
        return {chave: _jsonavel(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_jsonavel(item) for item in valor]
    return valor


def comparar(antes: dict, depois: dict) -> list[str]:
    """Casas diferentes. A contagem da tabela nova não conta como diferença."""
    diferencas: list[str] = []
    _andar(antes, depois, (), diferencas)
    return diferencas


def _caminho(partes: tuple) -> str:
    texto = ""
    for parte in partes:
        if isinstance(parte, int):
            texto += f"[{parte}]"
        else:
            texto = f"{texto}.{parte}" if texto else str(parte)
    return texto


def _mesmo(esquerda, direita) -> bool:
    if isinstance(esquerda, bool) or isinstance(direita, bool):
        return esquerda == direita
    if isinstance(esquerda, (int, float)) and isinstance(direita, (int, float)):
        return Decimal(str(esquerda)) == Decimal(str(direita))
    return esquerda == direita


def _andar(esquerda, direita, caminho: tuple, diferencas: list[str]) -> None:
    if isinstance(esquerda, dict) and isinstance(direita, dict):
        for chave in sorted(set(esquerda) | set(direita)):
            if caminho == ("contagens",) and chave in {
                "organizacao_funcoes",
                "clientes",
                "fornecedores",
                "kit_itens",
            }:
                continue
            if chave not in esquerda or chave not in direita:
                diferencas.append(_caminho(caminho + (chave,)))
                continue
            _andar(esquerda[chave], direita[chave], caminho + (chave,), diferencas)
        return
    if isinstance(esquerda, list) and isinstance(direita, list):
        if len(esquerda) != len(direita):
            diferencas.append(_caminho(caminho))
            return
        for indice, (item_a, item_b) in enumerate(zip(esquerda, direita)):
            _andar(item_a, item_b, caminho + (indice,), diferencas)
        return
    if not _mesmo(esquerda, direita):
        diferencas.append(_caminho(caminho))
