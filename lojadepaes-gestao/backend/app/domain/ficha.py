"""Ficha técnica da versão publicada. Chama as contas que já existem; não as refaz."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.custos_preco import visao as visao_preco
from app.domain.errors import ErroDeDominio
from app.domain.estoque import carregar_visao
from app.domain.funcoes import esta_ligada
from app.domain.perdas import massa_necessaria, resolver_receita
from app.domain.receitas import (
    _calcular,
    _json_hidratacao,
    _medido,
    _num,
    _versao_publicada,
    custo_por_base,
    detalhe,
)
from app.domain.verificacoes import e_agua
from app.models.estoque import Entrada, EntradaLinha, Ingrediente, ItemEstoque, Lote
from app.models.organizacao import Organizacao
from app.models.produtos import Familia, Produto, Receita


def _exigir_ligada(db: Session, organizacao_id: UUID) -> None:
    if not esta_ligada(db, organizacao_id, "ficha_tecnica"):
        raise ErroDeDominio("ficha_desligada", "A ficha técnica não está ligada.", status=404)


def _familia(db: Session, produto: Produto) -> str | None:
    if produto.familia_id is None:
        return None
    familia = db.get(Familia, produto.familia_id)
    return familia.nome if familia else None


def _ultima_entrada(db: Session, ingrediente_ids: list[UUID]) -> str | None:
    if not ingrediente_ids:
        return None
    dia = db.scalar(
        select(Entrada.data)
        .join(EntradaLinha, EntradaLinha.entrada_id == Entrada.id)
        .join(Lote, Lote.id == EntradaLinha.lote_id)
        .join(ItemEstoque, ItemEstoque.id == EntradaLinha.item_id)
        .where(
            ItemEstoque.ingrediente_id.in_(ingrediente_ids),
            Lote.custo_unidade_base.is_not(None),
        )
        .order_by(Entrada.data.desc())
        .limit(1)
    )
    return dia.isoformat() if dia is not None else None


def _exibir_mil(db: Session, estoque, ingrediente: Ingrediente | None) -> float | None:
    """Custo da unidade base × 1000, só para mostrar em kg ou L."""
    if ingrediente is None or ingrediente.unidade_base not in ("g", "ml"):
        return None
    if e_agua(ingrediente.nome, ingrediente.categoria):
        return 0.0
    unitario = custo_por_base(db, estoque, ingrediente)
    if unitario is None:
        return None
    return float(unitario * Decimal(1000))


def _conta_da_versao(db: Session, produto: Produto, receita: Receita, versao) -> dict:
    """Rascunho por cima de uma versão já publicada: a conta usa a cópia publicada."""
    linhas = []
    for ordem, bruta in enumerate(versao.linhas or [], start=1):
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
            )
        )
    receita_calc = SimpleNamespace(
        id=receita.id,
        produto_id=receita.produto_id,
        rendimento_quantidade=versao.rendimento_quantidade,
        rendimento_unidade=versao.rendimento_unidade,
        perda_percentual=versao.perda_percentual
        if versao.perda_percentual is not None
        else Decimal(0),
        peso_unidade_g=versao.peso_unidade_g,
    )
    estoque = carregar_visao(db)
    conta = _calcular(db, estoque, receita_calc, linhas)  # type: ignore[arg-type]
    conta["perdas"] = resolver_receita(
        db, receita, familia_id=produto.familia_id, massa_total_g=conta["total_massa_g"]
    )
    conta["hidratacao"] = _json_hidratacao(_medido(db, produto, linhas))
    conta["rendimento_quantidade"] = _num(versao.rendimento_quantidade)
    conta["rendimento_unidade"] = versao.rendimento_unidade
    conta["peso_unidade_g"] = _num(versao.peso_unidade_g)
    conta["rendimento"] = None
    return conta


def numeros_publicados(db: Session, produto: Produto) -> dict | None:
    """Números da versão publicada. Com a receita publicada, são os do detalhe atual."""
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
    if receita is None:
        return None
    versao = _versao_publicada(db, receita.id)
    if versao is None:
        return None
    conta = (
        detalhe(db, produto.id)
        if receita.situacao == "publicada"
        else _conta_da_versao(db, produto, receita, versao)
    )
    hid = conta.get("hidratacao") or None
    perdas = conta.get("perdas") or {}
    ids = []
    linhas = []
    for item in conta.get("linhas") or []:
        if item.get("ingrediente_id"):
            ids.append(UUID(str(item["ingrediente_id"])))
        linhas.append(
            {
                "ingrediente_id": item.get("ingrediente_id"),
                "ingrediente": item.get("nome"),
                "unidade": item.get("unidade"),
                "quantidade": item.get("quantidade"),
                "funcao": item.get("funcao"),
                "percentual_padeiro": item.get("percentual_padeiro"),
                "custo": item.get("custo"),
            }
        )
    publicada_em = versao.publicada_em
    return {
        "produto_id": str(produto.id),
        "produto": produto.nome,
        "familia": _familia(db, produto),
        "versao": versao.versao,
        "publicada_em": publicada_em.isoformat() if publicada_em is not None else None,
        "rendimento": conta.get("rendimento"),
        "rendimento_quantidade": conta.get("rendimento_quantidade"),
        "rendimento_unidade": conta.get("rendimento_unidade"),
        "ultima_entrada_custo": _ultima_entrada(db, ids),
        "tem_rascunho": receita.situacao != "publicada",
        "linhas": linhas,
        "massa_total_g": conta.get("total_massa_g"),
        "custo_ingredientes": conta.get("custo_total"),
        "custo_parcial": conta.get("custo_parcial"),
        "hidratacao": hid,
        "perdas": perdas,
        "peso_final_g": perdas.get("peso_final_g"),
        "unidades": perdas.get("unidades"),
        "peso_unidade_g": conta.get("peso_unidade_g"),
        "modo_fazer": list(versao.modo_fazer or []),
    }


def _texto(valor) -> str | None:
    """Decimal como texto, sem arredondar e sem notação científica."""
    if valor is None:
        return None
    numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    texto = format(numero, "f")
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def _moeda(valor) -> str | None:
    """O mesmo centavo de `_dinheiro`, em texto com 2 casas."""
    from app.domain.custos_preco import _dinheiro

    if valor is None:
        return None
    numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    return format(_dinheiro(numero), "f")


def _pedido_escala(pecas: str | None, massa_g: str | None) -> tuple[str, Decimal] | None:
    pecas_txt = (pecas or "").strip()
    massa_txt = (massa_g or "").strip()
    if pecas_txt and massa_txt:
        raise ErroDeDominio("escala_dupla", "Informe porções ou peso total, não os dois.", status=422)
    if not pecas_txt and not massa_txt:
        return None
    bruto = pecas_txt or massa_txt
    try:
        valor = Decimal(bruto)
    except Exception as erro:
        raise ErroDeDominio("escala_invalida", "A quantidade da variação não é um número.", status=422) from erro
    if valor <= 0:
        raise ErroDeDominio("escala_invalida", "A quantidade da variação precisa ser maior que zero.", status=422)
    return ("pecas" if pecas_txt else "massa_g", valor)


def _tipo(produto: Produto) -> str:
    from app.domain.receitas import _modo_massa

    return "preparo" if _modo_massa(produto) else "venda"


def _praticado(linha: dict | None) -> tuple[Decimal | None, str | None]:
    if not linha:
        return None, None
    loja = linha.get("loja") or []
    if loja:
        um = next((item for item in loja if item.get("unidades") == 1), loja[0])
        if um.get("preco_por_unidade") is None:
            return None, None
        return Decimal(str(um["preco_por_unidade"])), "loja"
    if linha.get("preco_manual") is not None:
        return Decimal(str(linha["preco_manual"])), "manual"
    return None, None


def _exatos(db: Session, org: Organizacao, produto: Produto, loja: Session | None) -> tuple[dict | None, dict]:
    guardar: dict = {}
    vista = visao_preco(
        db, org.id, loja, fonte_loja=bool(org.fonte_loja), incluir_id=produto.id, guardar=guardar
    )
    linha = next((item for item in vista["produtos"] if item["produto_id"] == str(produto.id)), None)
    return linha, guardar.get(str(produto.id), {})


def _linhas_contrato(db: Session, conta: dict) -> list[dict]:
    estoque = carregar_visao(db)
    saida = []
    for item in conta.get("linhas") or []:
        ing = None
        if item.get("ingrediente_id"):
            ing = db.get(Ingrediente, UUID(str(item["ingrediente_id"])))
        quantidade = item.get("quantidade")
        custo = item.get("custo")
        custo_kg = _exibir_mil(db, estoque, ing)
        saida.append(
            {
                "ingrediente_id": item.get("ingrediente_id"),
                "nome": item.get("nome") or "",
                "preparo_da_casa": bool(item.get("componente")),
                "unidade": item.get("unidade"),
                "peso_bruto": _texto(Decimal(str(quantidade)) * Decimal(str(item.get("fator_correcao") or 1))) or "0",
                "fator_correcao": _texto(item.get("fator_correcao") or 1) or "1",
                "peso_liquido": _texto(quantidade) or "0",
                "percentual_padeiro": _texto(item.get("percentual_padeiro")),
                "custo_kg": _moeda(custo_kg) if custo_kg is not None else None,
                "custo": _texto(custo),
                "sem_custo": custo is None,
            }
        )
    return saida


def _pecas_informadas(conta: dict, pecas: int, dividir: Decimal) -> bool:
    """Modo `unidades_rendimento`: a receita informa as peças e o cru sai da divisão.

    Com peso final gravado, é o mesmo critério de `resolver_receita`: o modo das
    peças fica se o peso final desse modo bate com o peso gravado em até 1,5 g.
    """
    if conta.get("rendimento_unidade") != "un":
        return False
    qtd = conta.get("rendimento_quantidade")
    if qtd is None or Decimal(str(qtd)) <= 0:
        return False
    n = int(Decimal(str(qtd)).to_integral_value(rounding=ROUND_HALF_UP))
    if n <= 0 or n != int(pecas):
        return False
    peso = conta.get("peso_unidade_g")
    if peso is None:
        return True
    coccao = ((conta.get("perdas") or {}).get("coccao") or {}).get("percentual")
    if coccao is None:
        return True
    cru = dividir / Decimal(n)
    final = (cru * (Decimal(1) - Decimal(str(coccao)) / Decimal(100))).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return abs(float(final) - float(peso)) <= 1.5


def _rendimento_contrato(conta: dict, tipo: str) -> dict:
    perdas = conta.get("perdas") or {}
    processo = (perdas.get("processo") or {}).get("percentual")
    coccao = (perdas.get("coccao") or {}).get("percentual")
    massa = conta.get("total_massa_g")
    pecas = perdas.get("unidades")
    cru = perdas.get("peso_cru_g")
    final = perdas.get("peso_final_g")
    massa_peca = _texto(cru)
    perda_g = None
    massa_dividir = None
    sobra = None
    gramas = None
    pecas_saida = int(pecas) if pecas else None
    if tipo == "preparo":
        pecas_saida = None
        massa_peca = None
        if conta.get("rendimento_unidade") == "g" and conta.get("rendimento_quantidade") is not None:
            gramas = _texto(conta.get("rendimento_quantidade"))
        else:
            rende = (conta.get("rendimento_massa") or {}).get("rende_g")
            gramas = _texto(rende if rende is not None else massa)
    elif pecas_saida and processo is not None and massa is not None:
        massa_d = Decimal(str(massa))
        perda = massa_d * Decimal(str(processo)) / Decimal(100)
        dividir = massa_d - perda
        perda_g = _texto(perda)
        massa_dividir = _texto(dividir)
        if cru is not None and _pecas_informadas(conta, pecas_saida, dividir):
            sobra = "0"
            massa_peca = _texto(dividir / Decimal(pecas_saida))
        elif cru is not None:
            resto = dividir - Decimal(pecas_saida) * Decimal(str(cru))
            if resto < 0:
                resto = Decimal(0)
            sobra = _texto(resto)
            massa_peca = _texto(cru)
    return {
        "massa_total_g": _texto(massa) or "0",
        "perda_processo_pct": _texto(processo),
        "perda_processo_g": perda_g,
        "massa_dividir_g": massa_dividir,
        "sobra_g": sobra,
        "pecas": pecas_saida,
        "massa_peca_g": massa_peca,
        "perda_coccao_pct": _texto(coccao),
        "peso_final_peca_g": _texto(final) if tipo != "preparo" else None,
        "gramas": gramas,
    }


def _producao_de(conta: dict, versao, receita) -> tuple[Decimal, Decimal, Decimal] | None:
    """Peso gravado, cocção e processo: os argumentos que a Produção passa a `massa_necessaria`.

    Sem peso final na receita, a Produção não usa essa conta. A ficha também não.
    """
    perdas = conta.get("perdas") or {}
    proc = (perdas.get("processo") or {}).get("percentual")
    coc = (perdas.get("coccao") or {}).get("percentual")
    final = getattr(versao, "peso_unidade_g", None)
    if final is None:
        final = getattr(receita, "peso_unidade_g", None)
    if final is None:
        final = perdas.get("peso_final_g")
    if final is None or proc is None or coc is None:
        return None
    return Decimal(str(final)), Decimal(str(coc)), Decimal(str(proc))


def _precos_contrato(linha: dict | None, exato: dict, tipo: str) -> dict:
    if tipo == "preparo":
        return {"balcao": None, "revenda": None}
    regra = (linha or {}).get("regra")
    origem = (linha or {}).get("regra_origem")
    praticado, origem_preco = _praticado(linha)
    total = exato.get("custo_total")
    resultado = None
    margem = None
    if praticado is not None and total is not None:
        resultado = praticado - total
        if praticado != 0:
            margem = resultado / praticado * Decimal(100)
    return {
        "balcao": {
            "regra": None
            if not regra
            else {"tipo": regra["tipo"], "valor": _texto(regra.get("valor")) or "0"},
            "origem": origem,
            "sugerido": _moeda((linha or {}).get("preco_sugerido")),
            "praticado": _moeda(praticado),
            "praticado_origem": origem_preco,
            "resultado": _texto(resultado),
            "margem_real": _texto(margem),
        },
        "revenda": _revenda_contrato(linha, total),
    }


def _revenda_contrato(linha: dict | None, total) -> dict | None:
    if not linha:
        return None
    regra = linha.get("regra_revenda")
    praticado = linha.get("preco_revenda_manual")
    if not regra and praticado is None:
        return None
    resultado = None
    margem = None
    if praticado is not None and total is not None:
        praticado_d = Decimal(str(praticado))
        total_d = Decimal(str(total))
        resultado = praticado_d - total_d
        if praticado_d != 0:
            margem = resultado / praticado_d * Decimal(100)
    return {
        "regra": None if not regra else {"tipo": regra["tipo"], "valor": _texto(regra.get("valor")) or "0"},
        "origem": linha.get("regra_revenda_origem"),
        "sugerido": _moeda(linha.get("preco_revenda_sugerido")),
        "praticado": _moeda(praticado),
        "praticado_origem": "manual" if praticado is not None else None,
        "resultado": _texto(resultado),
        "margem_real": _texto(margem),
    }


def _custos_unidade(exato: dict, conta: dict, tipo: str, produto: Produto | None = None) -> dict:
    embalagem = getattr(produto, "custo_embalagem", None) if produto is not None else None
    outros = getattr(produto, "custo_outros", None) if produto is not None else None
    if tipo == "preparo":
        por_kg = (conta.get("rendimento_massa") or {}).get("custo_por_kg")
        return {
            "ingredientes": _texto(por_kg),
            "fixo_por_kg": _moeda(exato.get("por_kg")),
            "fixo_rateado": _texto(exato.get("rateio")),
            "embalagem": _texto(embalagem) or "0",
            "outros": _texto(outros) or "0",
            "total": _texto(por_kg),
        }
    total = exato.get("custo_total")
    soma = Decimal(0)
    if embalagem:
        soma += Decimal(embalagem)
    if outros:
        soma += Decimal(outros)
    if soma and total is not None:
        total = Decimal(str(total)) + soma
    return {
        "ingredientes": _texto(exato.get("custo_variavel")),
        "fixo_por_kg": _moeda(exato.get("por_kg")),
        "fixo_rateado": _texto(exato.get("rateio")),
        "embalagem": _texto(embalagem) or "0",
        "outros": _texto(outros) or "0",
        "total": _texto(total),
    }


def _escala(
    linhas: list[dict],
    rendimento: dict,
    custos: dict,
    modo: str,
    pedido: Decimal,
    producao: tuple[Decimal, Decimal, Decimal] | None = None,
) -> dict:
    modo_escala = "proporcional"
    necessaria = None
    if modo == "pecas":
        base = rendimento.get("pecas")
        if not base:
            raise ErroDeDominio(
                "escala_sem_pecas",
                "A receita publicada não informa quantas porções rende.",
                status=422,
            )
        massa_base = Decimal(rendimento["massa_total_g"]) if rendimento.get("massa_total_g") else Decimal(0)
        inteiro = pedido == pedido.to_integral_value()
        if producao is not None and inteiro and massa_base > 0:
            final, coc, proc = producao
            necessaria = massa_necessaria(int(pedido), final, coc, proc)
            fator = necessaria / massa_base
            modo_escala = "producao"
        else:
            fator = pedido / Decimal(int(base))
        pedido_json: dict = {"pecas": int(pedido) if inteiro else float(pedido)}
    else:
        base_txt = rendimento.get("massa_total_g")
        base = Decimal(base_txt) if base_txt else Decimal(0)
        if base <= 0:
            raise ErroDeDominio(
                "escala_sem_massa",
                "A receita publicada não informa o peso total.",
                status=422,
            )
        fator = pedido / base
        pedido_json = {"massa_g": _texto(pedido) or "0"}
    novas = []
    for linha in linhas:
        custo = linha.get("custo")
        novas.append(
            {
                "ingrediente_id": linha.get("ingrediente_id"),
                "peso_bruto": _texto(Decimal(linha["peso_bruto"]) * fator) or "0",
                "peso_liquido": _texto(Decimal(linha["peso_liquido"]) * fator) or "0",
                "custo": None if custo is None else _texto(Decimal(custo) * fator),
            }
        )
    ingredientes = None
    if any(linha.get("custo") is not None for linha in linhas):
        soma = sum((Decimal(linha["custo"]) for linha in linhas if linha.get("custo") is not None), Decimal(0))
        ingredientes = _texto(soma * fator)
    massa_saida = necessaria if necessaria is not None else Decimal(rendimento["massa_total_g"]) * fator
    return {
        "pedido": pedido_json,
        "fator": _texto(fator) or "0",
        "modo": modo_escala,
        "linhas": novas,
        "massa_total_g": _texto(massa_saida) or "0",
        "massa_necessaria_g": None if necessaria is None else _texto(necessaria),
        "custo_ingredientes": ingredientes,
        "custo_unidade": custos.get("total"),
    }


def contrato(
    db: Session,
    org: Organizacao,
    produto: Produto,
    loja: Session | None,
    *,
    pecas: str | None = None,
    massa_g: str | None = None,
) -> dict:
    pedido = _pedido_escala(pecas, massa_g)
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
    if receita is None:
        raise ErroDeDominio("ficha_inexistente", "Esse produto não tem receita publicada.", status=404)
    versao = _versao_publicada(db, receita.id)
    if versao is None:
        raise ErroDeDominio("ficha_inexistente", "Esse produto não tem receita publicada.", status=404)
    conta = (
        detalhe(db, produto.id)
        if receita.situacao == "publicada"
        else _conta_da_versao(db, produto, receita, versao)
    )
    tipo = _tipo(produto)
    linha_preco, exato = _exatos(db, org, produto, loja)
    linhas = _linhas_contrato(db, conta)
    hid = conta.get("hidratacao") or {}
    rendimento = _rendimento_contrato(conta, tipo)
    custos = _custos_unidade(exato, conta, tipo, produto)
    exato_preco = dict(exato)
    base_total = exato.get("custo_total")
    acrescimo = Decimal(getattr(produto, "custo_embalagem", None) or 0) + Decimal(
        getattr(produto, "custo_outros", None) or 0
    )
    if acrescimo and base_total is not None:
        exato_preco["custo_total"] = Decimal(str(base_total)) + acrescimo
    publicada = versao.publicada_em
    corpo = {
        "produto": {
            "id": str(produto.id),
            "nome": produto.nome,
            "familia": _familia(db, produto),
            "tipo": tipo,
        },
        "versao": {
            "numero": versao.versao,
            "publicada_em": publicada.date().isoformat() if publicada is not None else None,
            "tem_rascunho": receita.situacao != "publicada",
        },
        "ultimo_custo_em": _ultima_entrada(
            db,
            [UUID(str(item["ingrediente_id"])) for item in linhas if item.get("ingrediente_id")],
        ),
        "linhas": linhas,
        "totais": {
            "peso_bruto": rendimento["massa_total_g"],
            "peso_liquido": rendimento["massa_total_g"],
            "custo_ingredientes": _texto(conta.get("custo_total")),
            "custo_parcial": bool(conta.get("custo_parcial")),
        },
        "hidratacao": {
            "total": _texto(hid.get("percentual")) if hid else None,
            "so_agua": _texto(hid.get("percentual_so_agua")) if hid else None,
        },
        "rendimento": rendimento,
        "custos_unidade": custos,
        "precos": _precos_contrato(linha_preco, exato_preco, tipo),
        "modo_de_preparo": [passo for passo in (versao.modo_fazer or []) if isinstance(passo, str)],
        "escala": None
        if pedido is None
        else _escala(
            linhas,
            rendimento,
            custos,
            pedido[0],
            pedido[1],
            _producao_de(conta, versao, receita),
        ),
    }
    return corpo


def resumo_de(corpo: dict) -> dict:
    tipo = corpo["produto"]["tipo"]
    balcao = (corpo.get("precos") or {}).get("balcao") or {}
    total = (corpo.get("custos_unidade") or {}).get("total")
    return {
        "produto_id": corpo["produto"]["id"],
        "nome": corpo["produto"]["nome"],
        "familia": corpo["produto"]["familia"],
        "tipo": tipo,
        "versao": corpo["versao"]["numero"],
        "tem_rascunho": corpo["versao"]["tem_rascunho"],
        "rendimento": {
            "pecas": corpo["rendimento"]["pecas"],
            "gramas": corpo["rendimento"]["gramas"],
        },
        "custo_unidade": _moeda(total) if tipo == "venda" else _moeda(total),
        "unidade_custo": "kg" if tipo == "preparo" else "peca",
        "custo_parcial": corpo["totais"]["custo_parcial"],
        "preco_balcao": None if tipo == "preparo" else balcao.get("praticado"),
    }


def listar(db: Session, organizacao_id: UUID, loja: Session | None = None) -> dict:
    _exigir_ligada(db, organizacao_id)
    org = db.get(Organizacao, organizacao_id)
    if org is None:
        raise ErroDeDominio("ficha_desligada", "A ficha técnica não está ligada.", status=404)
    produtos = db.scalars(
        select(Produto)
        .where(Produto.ativo.is_(True), Produto.modalidade == "produzido")
        .order_by(Produto.nome)
    )
    saida = []
    for produto in produtos:
        if numeros_publicados(db, produto) is None:
            continue
        saida.append(resumo_de(contrato(db, org, produto, loja)))
    return {"fichas": saida}


def obter(
    db: Session,
    org: Organizacao,
    produto_id: UUID,
    loja: Session | None,
    *,
    pecas: str | None = None,
    massa_g: str | None = None,
) -> dict:
    _exigir_ligada(db, org.id)
    produto = db.get(Produto, produto_id)
    if produto is not None and produto.ativo and produto.modalidade == "kit":
        from app.domain.cadastros import ficha_do_kit

        return ficha_do_kit(db, org, produto, loja)
    if produto is None or not produto.ativo or produto.modalidade != "produzido":
        raise ErroDeDominio("ficha_inexistente", "Esse produto produzido não existe.", status=404)
    return contrato(db, org, produto, loja, pecas=pecas, massa_g=massa_g)
