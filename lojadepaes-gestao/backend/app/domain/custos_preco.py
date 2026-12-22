"""Custos fixos rateados por kg e regra de preço (margem ou markup).

O preço da Loja só é lido. Nada daqui grava na Loja.
Não confundir com app.domain.custos (corrigir custo de lote).
"""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.domain.errors import ErroDeDominio
from app.domain.estoque import carregar_visao
from app.domain.perdas import resolver_receita
from app.domain.producao import calcular_foto
from app.domain.receitas import _calcular, _versao_publicada
from app.models.custos import CustoFixo, ParametrosCusto
from app.models.produtos import Familia, Produto, Receita

log = logging.getLogger("gestao.custos")

_CENTAVO = Decimal("0.01")
_CEM = Decimal(100)
_MIL = Decimal(1000)

_SQL_VARIANTES = text(
    """
    SELECT pv.id::text AS id,
           COALESCE(pv.display_name, p.name) AS variante,
           pv.price_cents AS price_cents,
           pv.physical_units AS physical_units,
           pv.units_per_pack AS units_per_pack
    FROM product_variants pv
    JOIN products p ON p.id = pv.product_id
    WHERE pv.is_active
      AND (pv.id = CAST(:origem AS uuid) OR pv.product_id = CAST(:origem AS uuid))
    ORDER BY pv.sort_order, pv.display_name
    """
)


def _num(valor: Decimal | None) -> float | None:
    if valor is None:
        return None
    return float(valor)


def _dinheiro(valor: Decimal) -> Decimal:
    return valor.quantize(_CENTAVO, rounding=ROUND_HALF_UP)


def _regra_de(tipo: str | None, valor: Decimal | None) -> dict | None:
    if tipo is None or valor is None:
        return None
    return {"tipo": tipo, "valor": float(valor)}


def _validar_regra(regra: dict | None) -> tuple[str | None, Decimal | None]:
    if regra is None:
        return None, None
    tipo = regra.get("tipo")
    if tipo not in ("margem", "markup"):
        raise ErroDeDominio("regra_tipo", "A regra precisa ser margem ou markup.")
    try:
        valor = Decimal(str(regra["valor"]))
    except Exception as erro:
        raise ErroDeDominio("regra_valor", "Informe um valor numérico para a regra.") from erro
    if tipo == "margem":
        if valor <= 0 or valor >= 100:
            raise ErroDeDominio(
                "margem_invalida",
                "A margem precisa ficar entre 0 e 100, sem incluir os extremos.",
            )
    elif valor <= 0:
        raise ErroDeDominio("markup_invalido", "O markup precisa ser maior que zero.")
    return tipo, valor


def _validar_massa(massa) -> Decimal | None:
    if massa is None:
        return None
    valor = Decimal(str(massa))
    if valor <= 0:
        raise ErroDeDominio("massa_invalida", "Os quilos produzidos no mês precisam ser maiores que zero.")
    return valor


def _parametros(db: Session, org_id: UUID) -> ParametrosCusto:
    atual = db.get(ParametrosCusto, org_id)
    if atual is not None:
        return atual
    atual = ParametrosCusto(organizacao_id=org_id)
    db.add(atual)
    db.flush()
    return atual


def _resolver_regra(
    produto: Produto, familia: Familia | None, geral: ParametrosCusto
) -> tuple[dict | None, str | None]:
    return _resolver_colunas(
        produto.regra_tipo,
        produto.regra_valor,
        familia.regra_tipo if familia else None,
        familia.regra_valor if familia else None,
        geral.regra_tipo,
        geral.regra_valor,
    )


def _resolver_revenda(
    produto: Produto, familia: Familia | None, geral: ParametrosCusto
) -> tuple[dict | None, str | None]:
    return _resolver_colunas(
        produto.regra_revenda_tipo,
        produto.regra_revenda_valor,
        familia.regra_revenda_tipo if familia else None,
        familia.regra_revenda_valor if familia else None,
        geral.regra_revenda_tipo,
        geral.regra_revenda_valor,
    )


def _resolver_colunas(p_tipo, p_valor, f_tipo, f_valor, g_tipo, g_valor) -> tuple[dict | None, str | None]:
    propria = _regra_de(p_tipo, p_valor)
    if propria is not None:
        return propria, "produto"
    da_familia = _regra_de(f_tipo, f_valor)
    if da_familia is not None:
        return da_familia, "familia"
    geral_r = _regra_de(g_tipo, g_valor)
    if geral_r is not None:
        return geral_r, "geral"
    return None, None


def _sugerido(regra: dict | None, custo_variavel: Decimal | None, custo_total: Decimal | None) -> Decimal | None:
    if regra is None:
        return None
    tipo = regra["tipo"]
    valor = Decimal(str(regra["valor"]))
    if tipo == "margem":
        if custo_variavel is None:
            return None
        denom = Decimal(1) - (valor / _CEM)
        if denom <= 0:
            return None
        return _dinheiro(custo_variavel / denom)
    if custo_total is None:
        return None
    return _dinheiro(custo_total * valor)


def _custo_publicado(
    db: Session, produto: Produto
) -> tuple[Decimal | None, bool, bool]:
    """Custo variável por unidade e se é parcial; e se há versão publicada."""
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
    if receita is None:
        return None, False, False
    versao = _versao_publicada(db, receita.id)
    if versao is None or not versao.linhas:
        return None, False, False
    linhas = []
    for ordem, bruta in enumerate(versao.linhas, start=1):
        ing_id = bruta.get("ingrediente_id")
        linhas.append(
            SimpleNamespace(
                id=uuid4(),
                ingrediente_id=UUID(str(ing_id)) if ing_id else None,
                texto=bruta.get("texto"),
                quantidade=Decimal(str(bruta["quantidade"])),
                unidade=str(bruta.get("unidade") or "g"),
                ordem=ordem,
                observacao=bruta.get("observacao"),
                origem=bruta.get("origem") or "manual",
                faixa_min=None,
                faixa_max=None,
                funcao=bruta.get("funcao") or "massa",
                fator_correcao=Decimal(str(bruta["fator_correcao"])) if bruta.get("fator_correcao") is not None else None,
            )
        )
    receita_calc = SimpleNamespace(
        id=receita.id,
        produto_id=receita.produto_id,
        rendimento_quantidade=versao.rendimento_quantidade
        if versao.rendimento_quantidade is not None
        else receita.rendimento_quantidade,
        rendimento_unidade=versao.rendimento_unidade or receita.rendimento_unidade,
        perda_percentual=versao.perda_percentual
        if versao.perda_percentual is not None
        else receita.perda_percentual,
        peso_unidade_g=versao.peso_unidade_g
        if versao.peso_unidade_g is not None
        else receita.peso_unidade_g,
    )
    visao = carregar_visao(db)
    conta = _calcular(db, visao, receita_calc, linhas)  # type: ignore[arg-type]
    perdas = resolver_receita(
        db, receita, familia_id=produto.familia_id, massa_total_g=conta["total_massa_g"]
    )
    custo = None
    if conta["custo_total"] is not None and perdas.get("unidades"):
        custo = Decimal(str(conta["custo_total"])) / Decimal(perdas["unidades"])
    elif conta.get("custo_por_unidade") is not None:
        custo = Decimal(str(conta["custo_por_unidade"]))
    return custo, bool(conta["custo_parcial"]), True


def _unidades_variante(physical_units, units_per_pack) -> tuple[int, str]:
    """Retorna (unidades, campo usado). Preferência: physical_units → units_per_pack → 1."""
    if physical_units is not None and Decimal(str(physical_units)) > 0:
        return int(Decimal(str(physical_units))), "physical_units"
    if units_per_pack is not None and Decimal(str(units_per_pack)) > 0:
        return int(Decimal(str(units_per_pack))), "units_per_pack"
    return 1, "default_1"


def _precos_loja(
    loja: Session | None,
    produto: Produto,
    custo_variavel: Decimal | None,
    custo_total: Decimal | None,
) -> list[dict]:
    if loja is None or produto.origem_loja_id is None:
        return []
    try:
        linhas = loja.execute(_SQL_VARIANTES, {"origem": str(produto.origem_loja_id)}).mappings().all()
    except Exception:
        log.exception("leitura da Loja falhou para o produto %s", produto.id)
        try:
            loja.rollback()
        except Exception:
            pass
        return []
    saida = []
    for linha in linhas:
        cents = linha["price_cents"]
        if cents is None:
            continue
        preco = _dinheiro(Decimal(cents) / _CEM)
        unidades, campo_unidades = _unidades_variante(linha["physical_units"], linha["units_per_pack"])
        saida.append(
            _linha_de_preco(
                linha["variante"] or "", unidades, campo_unidades, preco, custo_variavel, custo_total
            )
        )
    return saida


def _linha_de_preco(
    variante: str,
    unidades: int,
    campo_unidades: str,
    preco: Decimal,
    custo_variavel: Decimal | None,
    custo_total: Decimal | None,
) -> dict:
    """Uma linha de preço com MC, markup e resultado. Serve ao preço da Loja e ao informado."""
    por_un = _dinheiro(preco / Decimal(unidades))
    mc = None
    mc_pct = None
    markup = None
    resultado = None
    if custo_variavel is not None:
        mc = _dinheiro(por_un - custo_variavel)
        if por_un > 0:
            mc_pct = (mc / por_un * _CEM).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if custo_total is not None and custo_total > 0:
        markup = (por_un / custo_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        resultado = _dinheiro(por_un - custo_total)
    return {
        "variante": variante,
        "unidades": unidades,
        "campo_unidades": campo_unidades,
        "preco": float(preco),
        "preco_por_unidade": float(por_un),
        "mc": _num(mc),
        "mc_pct": _num(mc_pct),
        "markup": _num(markup),
        "resultado": _num(resultado),
    }


def _preco_proprio(
    produto: Produto,
    loja_linhas: list[dict],
    custo_variavel: Decimal | None,
    custo_total: Decimal | None,
) -> dict | None:
    """Preço informado no Gestão. Só vale quando o produto não tem preço na Loja."""
    if loja_linhas or produto.preco_manual is None:
        return None
    preco = _dinheiro(Decimal(produto.preco_manual))
    return _linha_de_preco(
        "Preço informado", 1, "preco_manual", preco, custo_variavel, custo_total
    )


def _exato_produzido(db: Session, produto: Produto, por_kg: Decimal | None) -> dict:
    """Custo variável, rateio e total por unidade, antes da embalagem e sem arredondar.

    É o mesmo trio que `visao` guarda para a ficha.
    """
    custo_var, parcial, publicada = _custo_publicado(db, produto)
    massa_g = None
    if publicada:
        foto = calcular_foto(db, produto.id, 1)
        massa_bruta = foto.get("massa_necessaria_g")
        if massa_bruta is not None:
            massa_g = Decimal(str(massa_bruta))
    rateio = None
    if massa_g is not None and por_kg is not None:
        rateio = massa_g / _MIL * por_kg
    custo_total = None
    if custo_var is not None:
        custo_total = custo_var + (rateio or Decimal(0))
    return {
        "custo_variavel": custo_var,
        "rateio": rateio,
        "custo_total": custo_total,
        "parcial": parcial,
        "publicada": publicada,
        "massa_g": massa_g,
    }


def visao(
    db: Session,
    org_id: UUID,
    loja: Session | None = None,
    *,
    fonte_loja: bool = False,
    incluir_id: UUID | None = None,
    guardar: dict | None = None,
) -> dict:
    """Custos e regras da organização da sessão. Loja só quando fonte_loja=True.

    `incluir_id` acrescenta um produzido que não está à venda (preparo da casa),
    na mesma conta. Sem esse argumento a lista é a de sempre.
    """
    loja_leitura = loja if fonte_loja else None
    params = _parametros(db, org_id)
    fixos = list(
        db.scalars(
            select(CustoFixo)
            .where(CustoFixo.ativo.is_(True))
            .order_by(CustoFixo.nome, CustoFixo.criado_em)
        )
    )
    total = sum((f.valor_mensal for f in fixos), Decimal(0))
    por_kg = None
    if params.massa_mensal_kg is not None and params.massa_mensal_kg > 0:
        por_kg = total / params.massa_mensal_kg

    familias = {
        f.id: f for f in db.scalars(select(Familia).order_by(Familia.nome))
    }
    produtos = list(
        db.scalars(
            select(Produto)
            .where(
                Produto.ativo.is_(True),
                Produto.modalidade == "produzido",
                Produto.uso_venda.is_(True),
            )
            .order_by(Produto.nome)
        )
    )
    if incluir_id is not None and all(item.id != incluir_id for item in produtos):
        extra = db.get(Produto, incluir_id)
        if extra is not None and extra.ativo and extra.modalidade == "produzido":
            produtos.append(extra)

    linhas_produtos = []
    for produto in produtos:
        familia = familias.get(produto.familia_id) if produto.familia_id else None
        exato = _exato_produzido(db, produto, por_kg)
        custo_var = exato["custo_variavel"]
        parcial = exato["parcial"]
        publicada = exato["publicada"]
        massa_g = exato["massa_g"]
        rateio = exato["rateio"]
        custo_total = exato["custo_total"]
        if guardar is not None:
            guardar[str(produto.id)] = {
                "custo_variavel": custo_var,
                "rateio": rateio,
                "custo_total": custo_total,
                "por_kg": por_kg,
                "parcial": parcial,
            }
        acrescimo = Decimal(produto.custo_embalagem or 0) + Decimal(produto.custo_outros or 0)
        if acrescimo:
            if custo_var is not None:
                custo_var = custo_var + acrescimo
            if custo_total is not None:
                custo_total = custo_total + acrescimo
        regra_propria = _regra_de(produto.regra_tipo, produto.regra_valor)
        regra, origem = _resolver_regra(produto, familia, params)
        sugerido = _sugerido(regra, custo_var, custo_total)
        precos_loja = _precos_loja(loja_leitura, produto, custo_var, custo_total)
        linhas_produtos.append(
            {
                "produto_id": str(produto.id),
                "nome": produto.nome,
                "familia_id": str(familia.id) if familia else None,
                "familia": familia.nome if familia else None,
                "receita_publicada": publicada,
                "massa_g": _num(massa_g),
                "custo_variavel": _num(_dinheiro(custo_var) if custo_var is not None else None),
                "custo_parcial": parcial,
                "rateio": _num(_dinheiro(rateio) if rateio is not None else None),
                "custo_total": _num(_dinheiro(custo_total) if custo_total is not None else None),
                "regra_propria": regra_propria,
                "regra": regra,
                "regra_origem": origem,
                "preco_sugerido": _num(sugerido),
                "loja": precos_loja,
                "preco_manual": _num(produto.preco_manual),
                "preco_proprio": _preco_proprio(produto, precos_loja, custo_var, custo_total),
                **_campos_revenda(produto, familia, params, custo_var, custo_total),
            }
        )

    for kit in db.scalars(
        select(Produto).where(Produto.ativo.is_(True), Produto.modalidade == "kit").order_by(Produto.nome)
    ):
        if guardar is not None:
            guardar["__por_kg__"] = por_kg
        linhas_produtos.append(_linha_kit(db, kit, familias, params, por_kg, loja_leitura, guardar))

    return {
        "parametros": {
            "massa_mensal_kg": _num(params.massa_mensal_kg),
            "regra": _regra_de(params.regra_tipo, params.regra_valor),
            "regra_revenda": _regra_de(params.regra_revenda_tipo, params.regra_revenda_valor),
            "custo_fixo_total": float(_dinheiro(total)),
            "custo_fixo_por_kg": _num(_dinheiro(por_kg) if por_kg is not None else None),
        },
        "custos_fixos": [
            {"id": str(f.id), "nome": f.nome, "valor_mensal": float(_dinheiro(f.valor_mensal))}
            for f in fixos
        ],
        "familias": [
            {
                "id": str(f.id),
                "nome": f.nome,
                "regra": _regra_de(f.regra_tipo, f.regra_valor),
                "regra_revenda": _regra_de(f.regra_revenda_tipo, f.regra_revenda_valor),
            }
            for f in sorted(familias.values(), key=lambda x: x.nome.lower())
        ],
        "produtos": linhas_produtos,
    }


def _devolver(db: Session, org_id: UUID, loja: Session | None, fonte_loja: bool) -> dict:
    return visao(db, org_id, loja, fonte_loja=fonte_loja)


def salvar_parametros(
    db: Session, org_id: UUID, dados: dict, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    params = _parametros(db, org_id)
    params.massa_mensal_kg = _validar_massa(dados.get("massa_mensal_kg"))
    tipo, valor = _validar_regra(dados.get("regra"))
    params.regra_tipo = tipo
    params.regra_valor = valor
    if "regra_revenda" in dados:
        tipo_r, valor_r = _validar_regra(dados.get("regra_revenda"))
        params.regra_revenda_tipo = tipo_r
        params.regra_revenda_valor = valor_r
    db.flush()
    return _devolver(db, org_id, loja, fonte_loja)


def criar_fixo(
    db: Session, org_id: UUID, dados: dict, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    nome = " ".join((dados.get("nome") or "").split())
    if not nome:
        raise ErroDeDominio("nome_vazio", "Informe o nome do custo fixo.")
    valor = Decimal(str(dados["valor_mensal"]))
    if valor < 0:
        raise ErroDeDominio("valor_negativo", "O valor mensal não pode ser negativo.")
    db.add(CustoFixo(organizacao_id=org_id, nome=nome, valor_mensal=valor, ativo=True))
    db.flush()
    return _devolver(db, org_id, loja, fonte_loja)


def editar_fixo(
    db: Session, fixo_id: UUID, dados: dict, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    fixo = db.get(CustoFixo, fixo_id)
    if fixo is None or not fixo.ativo:
        raise ErroDeDominio("custo_inexistente", "Esse custo fixo não existe.", status=404)
    nome = " ".join((dados.get("nome") or "").split())
    if not nome:
        raise ErroDeDominio("nome_vazio", "Informe o nome do custo fixo.")
    valor = Decimal(str(dados["valor_mensal"]))
    if valor < 0:
        raise ErroDeDominio("valor_negativo", "O valor mensal não pode ser negativo.")
    fixo.nome = nome
    fixo.valor_mensal = valor
    db.flush()
    return _devolver(db, fixo.organizacao_id, loja, fonte_loja)


def apagar_fixo(
    db: Session, fixo_id: UUID, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    fixo = db.get(CustoFixo, fixo_id)
    if fixo is None or not fixo.ativo:
        raise ErroDeDominio("custo_inexistente", "Esse custo fixo não existe.", status=404)
    fixo.ativo = False
    db.flush()
    return _devolver(db, fixo.organizacao_id, loja, fonte_loja)


def regra_familia(
    db: Session, familia_id: UUID, regra: dict | None, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    familia = db.get(Familia, familia_id)
    if familia is None:
        raise ErroDeDominio("familia_inexistente", "Essa família não existe.", status=404)
    tipo, valor = _validar_regra(regra)
    familia.regra_tipo = tipo
    familia.regra_valor = valor
    db.flush()
    return _devolver(db, familia.organizacao_id, loja, fonte_loja)


def regra_produto(
    db: Session, produto_id: UUID, regra: dict | None, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    tipo, valor = _validar_regra(regra)
    produto.regra_tipo = tipo
    produto.regra_valor = valor
    db.flush()
    return _devolver(db, produto.organizacao_id, loja, fonte_loja)


def preco_produto(
    db: Session,
    produto_id: UUID,
    preco: Decimal | None,
    loja: Session | None = None,
    *,
    fonte_loja: bool = False,
) -> dict:
    """Grava (ou limpa, com None) o preço informado do produto. Devolve a visão de custos."""
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    if preco is None:
        produto.preco_manual = None
    else:
        valor = _dinheiro(Decimal(str(preco)))
        if valor <= 0:
            raise ErroDeDominio("preco_invalido", "O preço precisa ser maior que zero.")
        produto.preco_manual = valor
    db.flush()
    return _devolver(db, produto.organizacao_id, loja, fonte_loja)


def _campos_revenda(produto, familia, params, custo_var, custo_total) -> dict:
    propria = _regra_de(produto.regra_revenda_tipo, produto.regra_revenda_valor)
    regra, origem = _resolver_revenda(produto, familia, params)
    return {
        "modalidade": "kit" if produto.modalidade == "kit" else "produzido",
        "regra_revenda_propria": propria,
        "regra_revenda": regra,
        "regra_revenda_origem": origem,
        "preco_revenda_sugerido": _num(_sugerido(regra, custo_var, custo_total)),
        "preco_revenda_manual": _num(produto.preco_revenda_manual),
        "custo_embalagem": _num(produto.custo_embalagem),
        "custo_outros": _num(produto.custo_outros),
    }


def conta_comprado(db: Session, produto: Produto) -> tuple[Decimal | None, bool]:
    """Custo médio dos lotes com saldo do item ligado, por unidade de venda."""
    from app.domain.estoque import carregar_visao
    from app.models.estoque import ItemEstoque

    if produto.item_estoque_id is None:
        return None, True
    item = db.get(ItemEstoque, produto.item_estoque_id)
    if item is None:
        return None, True
    visao = carregar_visao(db)
    com_saldo = [
        lv
        for lv in visao.lotes
        if lv.item.id == item.id and lv.saldo > 0 and lv.lote.custo_unidade_base is not None
    ]
    if not com_saldo:
        return None, True
    peso = sum((lv.saldo for lv in com_saldo), Decimal(0))
    if peso <= 0:
        return None, True
    medio = sum((lv.saldo * lv.lote.custo_unidade_base for lv in com_saldo), Decimal(0)) / peso
    if item.unidade_controle == "embalagem" and item.conteudo_embalagem:
        return medio * Decimal(item.conteudo_embalagem), False
    ing = visao.ingredientes.get(item.ingrediente_id)
    if produto.unidade_venda == "kg" and ing is not None and ing.unidade_base == "g":
        return medio * Decimal(1000), False
    return medio, False


def exatos_do_kit(db: Session, kit: Produto, por_kg: Decimal | None, guardar: dict | None = None) -> dict:
    """Composição e somas do kit em Decimal, sem arredondar.

    `custo_unidade` de cada item é o custo total exato por unidade (no comprado, o médio de hoje).
    `ingredientes` soma quantidade × custo variável. `fixo_rateado` soma quantidade × rateio.
    `total` soma os custos da composição mais a embalagem e os outros do próprio kit.
    `custo_var` e `custo_total` são os mesmos totais que `/custos` arredonda no fim.
    """
    from app.models.cadastros import KitItem

    composicao = []
    variavel = Decimal(0)
    fixo = Decimal(0)
    soma = Decimal(0)
    parcial = False
    algum_var = False
    algum_total = False
    for peca in db.scalars(select(KitItem).where(KitItem.kit_id == kit.id).order_by(KitItem.ordem)):
        qtd = Decimal(peca.quantidade)
        alvo = db.get(Produto, peca.item_id)
        if alvo is None or not alvo.ativo:
            parcial = True
            continue
        if alvo.modalidade == "comprado":
            cv, parc = conta_comprado(db, alvo)
            rateio = Decimal(0) if cv is not None else None
            ct = cv
            tipo = "comprado"
            parcial = parcial or parc or cv is None
        else:
            exato = (guardar or {}).get(str(alvo.id))
            if not isinstance(exato, dict) or "custo_variavel" not in exato:
                exato = _exato_produzido(db, alvo, por_kg)
            cv = exato["custo_variavel"]
            rateio = exato["rateio"]
            ct = exato["custo_total"]
            acrescimo_item = Decimal(alvo.custo_embalagem or 0) + Decimal(alvo.custo_outros or 0)
            if ct is not None and acrescimo_item:
                ct = ct + acrescimo_item
            tipo = "venda" if alvo.uso_venda else "preparo"
            parcial = parcial or bool(exato.get("parcial")) or cv is None
        if cv is not None:
            variavel += qtd * cv
            algum_var = True
        if rateio is not None:
            fixo += qtd * rateio
        if ct is not None:
            soma += qtd * ct
            algum_total = True
        composicao.append(
            {
                "item_id": str(alvo.id),
                "nome": alvo.nome,
                "tipo": tipo,
                "quantidade": qtd,
                "custo_unidade": ct,
                "custo": None if ct is None else qtd * ct,
            }
        )
    extra = Decimal(kit.custo_embalagem or 0) + Decimal(kit.custo_outros or 0)
    custo_var = (soma - fixo + extra) if algum_var else None
    custo_total = (soma + extra) if algum_total else None
    rateio_kit = None
    if custo_var is not None and custo_total is not None:
        rateio_kit = custo_total - custo_var
    return {
        "composicao": composicao,
        "ingredientes": variavel if algum_var else None,
        "fixo_rateado": fixo if algum_var or algum_total else None,
        "total": custo_total,
        "custo_var": custo_var,
        "custo_total": custo_total,
        "rateio": rateio_kit,
        "parcial": parcial,
    }


def _linha_kit(db, kit, familias, params, por_kg, loja_leitura, guardar=None) -> dict:
    familia = familias.get(kit.familia_id) if kit.familia_id else None
    exatos = exatos_do_kit(db, kit, por_kg, guardar)
    custo_var = exatos["custo_var"]
    custo_total = exatos["custo_total"]
    rateio = exatos["rateio"]
    parcial = exatos["parcial"]
    regra_propria = _regra_de(kit.regra_tipo, kit.regra_valor)
    regra, origem = _resolver_regra(kit, familia, params)
    sugerido = _sugerido(regra, custo_var, custo_total)
    precos_loja = _precos_loja(loja_leitura, kit, custo_var, custo_total)
    return {
        "produto_id": str(kit.id),
        "nome": kit.nome,
        "familia_id": str(familia.id) if familia else None,
        "familia": familia.nome if familia else None,
        "receita_publicada": True,
        "massa_g": None,
        "custo_variavel": _num(_dinheiro(custo_var) if custo_var is not None else None),
        "custo_parcial": parcial,
        "rateio": _num(_dinheiro(rateio) if rateio is not None else None),
        "custo_total": _num(_dinheiro(custo_total) if custo_total is not None else None),
        "regra_propria": regra_propria,
        "regra": regra,
        "regra_origem": origem,
        "preco_sugerido": _num(sugerido),
        "loja": precos_loja,
        "preco_manual": _num(kit.preco_manual),
        "preco_proprio": _preco_proprio(kit, precos_loja, custo_var, custo_total),
        **_campos_revenda(kit, familia, params, custo_var, custo_total),
    }


def regra_revenda_familia(
    db: Session, familia_id: UUID, regra: dict | None, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    familia = db.get(Familia, familia_id)
    if familia is None:
        raise ErroDeDominio("familia_inexistente", "Essa família não existe.", status=404)
    tipo, valor = _validar_regra(regra)
    familia.regra_revenda_tipo = tipo
    familia.regra_revenda_valor = valor
    db.flush()
    return _devolver(db, familia.organizacao_id, loja, fonte_loja)


def regra_revenda_produto(
    db: Session, produto_id: UUID, regra: dict | None, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    tipo, valor = _validar_regra(regra)
    produto.regra_revenda_tipo = tipo
    produto.regra_revenda_valor = valor
    db.flush()
    return _devolver(db, produto.organizacao_id, loja, fonte_loja)


def preco_revenda_produto(
    db: Session, produto_id: UUID, preco: Decimal | None, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    if preco is None:
        produto.preco_revenda_manual = None
    else:
        valor = _dinheiro(Decimal(str(preco)))
        if valor <= 0:
            raise ErroDeDominio("preco_invalido", "O preço precisa ser maior que zero.")
        produto.preco_revenda_manual = valor
    db.flush()
    return _devolver(db, produto.organizacao_id, loja, fonte_loja)


def extras_produto(
    db: Session, produto_id: UUID, dados: dict, loja: Session | None = None, *, fonte_loja: bool = False
) -> dict:
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    for campo in ("custo_embalagem", "custo_outros"):
        valor = dados.get(campo)
        if valor is None:
            setattr(produto, campo, None)
            continue
        numero = Decimal(str(valor))
        if numero < 0:
            raise ErroDeDominio("valor_negativo", "O valor não pode ser negativo.")
        setattr(produto, campo, numero)
    db.flush()
    return _devolver(db, produto.organizacao_id, loja, fonte_loja)
