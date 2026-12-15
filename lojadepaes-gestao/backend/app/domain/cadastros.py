"""Clientes, fornecedores, itens e kits. Números em texto decimal."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.assinatura import conferir_limite_receitas
from app.domain.contexto import Contexto
from app.domain.errors import ErroDeDominio
from app.domain.estoque import carregar_visao, controla_estoque, ingredientes_com_entrada, vence_primeiro
from app.domain.normalizacao import normalizar
from app.domain.receitas import _versao_publicada
from app.models.cadastros import Cliente, Fornecedor, KitItem
from app.models.estoque import Entrada, EntradaLinha, Ingrediente, ItemEstoque
from app.models.organizacao import Organizacao
from app.models.produtos import Familia, Produto, Receita, ReceitaLinha

_ZERO = Decimal(0)


def _texto(valor) -> str | None:
    if valor is None:
        return None
    numero = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    texto = format(numero, "f")
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def _documento(valor: str | None) -> str | None:
    if valor is None or not str(valor).strip():
        return None
    digitos = "".join(c for c in str(valor) if c.isdigit())
    if len(digitos) not in (11, 14):
        raise ErroDeDominio("documento_invalido", "O documento precisa ter 11 ou 14 dígitos.")
    return digitos


def _opcional(valor: str | None) -> str | None:
    if valor is None:
        return None
    texto = " ".join(str(valor).split())
    return texto or None


def _decimal_positivo(valor, *, minimo: Decimal | None = None) -> Decimal | None:
    if valor is None or valor == "":
        return None
    numero = Decimal(str(valor))
    if minimo is not None and numero < minimo:
        raise ErroDeDominio("valor_invalido", "O valor não pode ser menor que o mínimo.")
    if minimo is None and numero <= 0:
        raise ErroDeDominio("valor_invalido", "O valor precisa ser maior que zero.")
    return numero


# ---------------------------------------------------------------- pessoas


def _pessoa(obj, *, tipo: str | None = None, entrega: str | None = None, prazo: str | None = None) -> dict:
    corpo = {
        "id": str(obj.id),
        "nome": obj.nome,
        "documento": obj.documento,
        "contato": obj.contato,
        "telefone": obj.telefone,
        "email": obj.email,
        "observacao": obj.observacao,
        "ativo": bool(obj.ativo),
    }
    if tipo is not None or isinstance(obj, Cliente):
        corpo["tipo"] = obj.tipo
        corpo["entrega"] = obj.entrega
    else:
        corpo["prazo_entrega"] = obj.prazo_entrega
    return corpo


def listar_clientes(db: Session) -> dict:
    linhas = [
        _pessoa(c)
        for c in db.scalars(select(Cliente).where(Cliente.ativo.is_(True)).order_by(Cliente.nome))
    ]
    return {"clientes": linhas}


def detalhe_cliente(db: Session, cliente_id: UUID, loja: Session | None, org: Organizacao) -> dict:
    cliente = db.get(Cliente, cliente_id)
    if cliente is None:
        raise ErroDeDominio("cliente_inexistente", "Esse cliente não existe.", status=404)
    from app.domain.custos_preco import visao

    quadro = visao(db, org.id, loja, fonte_loja=bool(org.fonte_loja))
    precos = []
    for produto in quadro["produtos"]:
        if cliente.tipo == "revenda":
            valor = produto.get("preco_revenda_manual")
            if valor is None:
                valor = produto.get("preco_revenda_sugerido")
        else:
            proprio = produto.get("preco_proprio") or {}
            valor = proprio.get("valor") if isinstance(proprio, dict) else None
            if valor is None:
                valor = produto.get("preco_sugerido")
        precos.append(
            {"produto_id": produto["produto_id"], "nome": produto["nome"], "preco": _texto(valor)}
        )
    return {**_pessoa(cliente), "precos": precos}


def _gravar_cliente(cliente: Cliente, dados: dict) -> None:
    if "nome" in dados and dados["nome"] is not None:
        nome = " ".join(str(dados["nome"]).split())
        if not nome:
            raise ErroDeDominio("nome_vazio", "Dê um nome ao cliente.")
        cliente.nome = nome
        cliente.nome_normalizado = normalizar(nome)
    if "documento" in dados:
        cliente.documento = _documento(dados.get("documento"))
    if "tipo" in dados and dados["tipo"] is not None:
        if dados["tipo"] not in ("balcao", "revenda"):
            raise ErroDeDominio("tipo_invalido", "O tipo é Balcão ou Revenda.")
        cliente.tipo = dados["tipo"]
    for campo in ("contato", "telefone", "email", "entrega", "observacao"):
        if campo in dados:
            setattr(cliente, campo, _opcional(dados.get(campo)))
    if "ativo" in dados and dados["ativo"] is not None:
        cliente.ativo = bool(dados["ativo"])


def criar_cliente(ctx: Contexto, dados: dict, loja, org: Organizacao) -> dict:
    cliente = Cliente(tipo=dados.get("tipo") or "balcao", nome="", nome_normalizado="")
    _gravar_cliente(cliente, dados)
    if not cliente.nome:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao cliente.")
    ctx.db.add(cliente)
    ctx.db.flush()
    return detalhe_cliente(ctx.db, cliente.id, loja, org)


def editar_cliente(ctx: Contexto, cliente_id: UUID, dados: dict, loja, org: Organizacao) -> dict:
    cliente = ctx.db.get(Cliente, cliente_id)
    if cliente is None:
        raise ErroDeDominio("cliente_inexistente", "Esse cliente não existe.", status=404)
    _gravar_cliente(cliente, dados)
    ctx.db.flush()
    return detalhe_cliente(ctx.db, cliente.id, loja, org)


def listar_fornecedores(db: Session) -> dict:
    return {
        "fornecedores": [
            _pessoa(f)
            for f in db.scalars(select(Fornecedor).where(Fornecedor.ativo.is_(True)).order_by(Fornecedor.nome))
        ]
    }


def _custo_apresentado(medio: Decimal | None, unidade_base: str) -> str | None:
    """Por kg, L ou un, a partir do custo na unidade base (g, ml ou un)."""
    if medio is None:
        return None
    if unidade_base == "g":
        return _texto(medio * Decimal(1000))
    if unidade_base == "ml":
        return _texto(medio * Decimal(1000))
    return _texto(medio)


def detalhe_fornecedor(db: Session, fornecedor_id: UUID) -> dict:
    fornecedor = db.get(Fornecedor, fornecedor_id)
    if fornecedor is None:
        raise ErroDeDominio("fornecedor_inexistente", "Esse fornecedor não existe.", status=404)
    entradas = list(
        db.scalars(
            select(Entrada).where(Entrada.fornecedor_id == fornecedor.id).order_by(Entrada.data.desc(), Entrada.criada_em.desc()).limit(10)
        )
    )
    visao = carregar_visao(db)
    vistos: dict[UUID, dict] = {}
    for entrada in db.scalars(select(Entrada).where(Entrada.fornecedor_id == fornecedor.id).order_by(Entrada.data.desc())):
        linhas = list(db.scalars(select(EntradaLinha).where(EntradaLinha.entrada_id == entrada.id)))
        for linha in linhas:
            item = visao.itens.get(linha.item_id)
            if item is None:
                continue
            ing = visao.ingredientes.get(item.ingrediente_id)
            if ing is None or ing.id in vistos:
                continue
            lotes = [lv for lv in visao.lotes if lv.item.id == item.id and lv.lote.custo_unidade_base is not None]
            ultimo = max(lotes, key=lambda lv: (lv.lote.criado_em, str(lv.lote.id))) if lotes else None
            vistos[ing.id] = {
                "ingrediente_id": str(ing.id),
                "nome": ing.nome,
                "ultimo_custo": _custo_apresentado(
                    ultimo.lote.custo_unidade_base if ultimo else None, ing.unidade_base
                ),
                "unidade": ing.unidade_base,
                "saldo": _texto(visao.saldo_do_ingrediente(ing.id)),
            }
    resumo_entradas = []
    for entrada in entradas:
        linhas = list(db.scalars(select(EntradaLinha).where(EntradaLinha.entrada_id == entrada.id)))
        valor = sum((Decimal(l.valor_pago) for l in linhas if l.valor_pago is not None), _ZERO)
        resumo_entradas.append(
            {
                "id": str(entrada.id),
                "data": entrada.data.isoformat(),
                "itens": len(linhas),
                "valor": _texto(valor) if any(l.valor_pago is not None for l in linhas) else None,
            }
        )
    return {**_pessoa(fornecedor), "itens": list(vistos.values()), "entradas": resumo_entradas}


def criar_fornecedor(ctx: Contexto, dados: dict) -> dict:
    fornecedor = Fornecedor(nome="", nome_normalizado="")
    _gravar_fornecedor(fornecedor, dados)
    if not fornecedor.nome:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao fornecedor.")
    ctx.db.add(fornecedor)
    ctx.db.flush()
    return detalhe_fornecedor(ctx.db, fornecedor.id)


def editar_fornecedor(ctx: Contexto, fornecedor_id: UUID, dados: dict) -> dict:
    fornecedor = ctx.db.get(Fornecedor, fornecedor_id)
    if fornecedor is None:
        raise ErroDeDominio("fornecedor_inexistente", "Esse fornecedor não existe.", status=404)
    _gravar_fornecedor(fornecedor, dados)
    ctx.db.flush()
    return detalhe_fornecedor(ctx.db, fornecedor.id)


def _gravar_fornecedor(fornecedor: Fornecedor, dados: dict) -> None:
    if "nome" in dados and dados["nome"] is not None:
        nome = " ".join(str(dados["nome"]).split())
        if not nome:
            raise ErroDeDominio("nome_vazio", "Dê um nome ao fornecedor.")
        fornecedor.nome = nome
        fornecedor.nome_normalizado = normalizar(nome)
    if "documento" in dados:
        fornecedor.documento = _documento(dados.get("documento"))
    for campo in ("contato", "telefone", "email", "prazo_entrega", "observacao"):
        if campo in dados:
            setattr(fornecedor, campo, _opcional(dados.get(campo)))
    if "ativo" in dados and dados["ativo"] is not None:
        fornecedor.ativo = bool(dados["ativo"])


# ---------------------------------------------------------------- itens


def _situacao(visao, ing: Ingrediente, com_entrada: set[UUID], hoje: date) -> str | None:
    if not controla_estoque(ing):
        return None
    saldo = visao.saldo_do_ingrediente(ing.id)
    if saldo <= 0 and ing.id in com_entrada:
        return "falta"
    if saldo <= 0:
        return None
    primeiro = vence_primeiro(visao.lotes_do_ingrediente(ing.id))
    if primeiro is not None and primeiro <= hoje + timedelta(days=7):
        return "acabando"
    return "ok"


def _por_do_custo(unidade_base: str, tipo: str) -> str:
    if tipo == "kit":
        return "kit"
    if tipo in ("venda", "preparo"):
        return "peca"
    if unidade_base == "ml":
        return "L"
    if unidade_base == "un":
        return "un"
    return "kg"


def listar_itens(db: Session, org: Organizacao, loja, hoje: date) -> dict:
    from app.domain.custos_preco import conta_comprado, visao

    quadro = visao(db, org.id, loja, fonte_loja=bool(org.fonte_loja))
    por_id = {p["produto_id"]: p for p in quadro["produtos"]}
    vis = carregar_visao(db)
    com_entrada = ingredientes_com_entrada(db)
    uso = {}
    for linha in db.scalars(select(ReceitaLinha).where(ReceitaLinha.ingrediente_id.is_not(None))):
        uso[linha.ingrediente_id] = uso.get(linha.ingrediente_id, 0) + 1
    itens = []
    for ing in sorted(vis.ingredientes.values(), key=lambda i: i.nome.lower()):
        if not ing.ativo or ing.produto_id is not None:
            continue
        medio = None
        from app.domain.receitas import custo_de_lotes

        base = custo_de_lotes(vis, ing.id)
        if base is not None:
            medio = _custo_apresentado(base, ing.unidade_base)
        saldo = vis.saldo_do_ingrediente(ing.id)
        itens.append(
            {
                "id": str(ing.id),
                "nome": ing.nome,
                "tipo": "ingrediente",
                "estoque": {"saldo": _texto(saldo) or "0", "unidade": ing.unidade_base},
                "situacao_estoque": _situacao(vis, ing, com_entrada, hoje),
                "custo": None if medio is None else {"valor": medio, "por": _por_do_custo(ing.unidade_base, "ingrediente")},
                "receita_versao": None,
                "usado_em": uso.get(ing.id, 0),
                "kit_itens": None,
                "preco_balcao": None,
            }
        )
    produtos = list(db.scalars(select(Produto).where(Produto.ativo.is_(True)).order_by(Produto.nome)))
    for produto in produtos:
        if produto.modalidade == "kit":
            tipo = "kit"
        elif produto.modalidade == "comprado":
            tipo = "comprado"
        elif produto.uso_venda:
            tipo = "venda"
        else:
            tipo = "preparo"
        linha = por_id.get(str(produto.id))
        custo = None
        if linha and linha.get("custo_variavel") is not None and tipo in ("venda", "preparo", "kit"):
            custo = {"valor": _texto(linha["custo_variavel"]), "por": _por_do_custo("g", tipo)}
        if tipo == "comprado":
            valor, _parc = conta_comprado(db, produto)
            item = db.get(ItemEstoque, produto.item_estoque_id) if produto.item_estoque_id else None
            ing = vis.ingredientes.get(item.ingrediente_id) if item else None
            unidade = ing.unidade_base if ing else "un"
            custo = None if valor is None else {"valor": _texto(valor), "por": "un"}
            saldo = None
            if item is not None:
                saldo = sum((lv.saldo for lv in vis.lotes if lv.item.id == item.id), _ZERO)
            estoque = None if saldo is None else {"saldo": _texto(saldo) or "0", "unidade": unidade}
            situacao = None
        else:
            estoque = None
            situacao = None
        versao = None
        if tipo in ("venda", "preparo"):
            receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
            if receita is not None:
                publicada = _versao_publicada(db, receita.id)
                versao = publicada.versao if publicada else None
        preco = None
        if linha:
            proprio = linha.get("preco_proprio") or {}
            preco = _texto(proprio.get("valor") if isinstance(proprio, dict) else None)
            if preco is None:
                preco = _texto(linha.get("preco_sugerido"))
        n_kit = None
        if tipo == "kit":
            n_kit = int(
                db.scalar(select(func.count()).select_from(KitItem).where(KitItem.kit_id == produto.id))
                or 0
            )
        itens.append(
            {
                "id": str(produto.id),
                "nome": produto.nome,
                "tipo": tipo,
                "estoque": estoque,
                "situacao_estoque": situacao,
                "custo": custo,
                "receita_versao": versao,
                "usado_em": None,
                "kit_itens": n_kit,
                "preco_balcao": preco if tipo != "preparo" else None,
            }
        )
    itens.sort(key=lambda i: i["nome"].lower())
    return {"itens": itens}


def detalhe_ingrediente_item(db: Session, ingrediente_id: UUID, hoje: date) -> dict:
    from app.domain.receitas import custo_de_lotes

    vis = carregar_visao(db)
    ing = vis.ingredientes.get(ingrediente_id)
    if ing is None:
        raise ErroDeDominio("ingrediente_inexistente", "Esse ingrediente não existe.", status=404)
    lotes = []
    for lv in vis.lotes_do_ingrediente(ing.id):
        if lv.saldo <= 0:
            continue
        entrada = db.scalar(
            select(Entrada)
            .join(EntradaLinha, EntradaLinha.entrada_id == Entrada.id)
            .where(EntradaLinha.lote_id == lv.lote.id)
            .order_by(Entrada.data.desc())
        )
        lotes.append(
            {
                "id": str(lv.lote.id),
                "entrada_em": entrada.data.isoformat() if entrada else None,
                "saldo": _texto(lv.saldo) or "0",
                "unidade": ing.unidade_base,
                "validade": lv.lote.validade.isoformat() if lv.lote.validade else None,
                "custo": _custo_apresentado(lv.lote.custo_unidade_base, ing.unidade_base),
            }
        )
    usados = []
    for linha in db.scalars(select(ReceitaLinha).where(ReceitaLinha.ingrediente_id == ing.id)):
        receita = db.get(Receita, linha.receita_id)
        if receita is None:
            continue
        produto = db.get(Produto, receita.produto_id)
        if produto is None:
            continue
        usados.append(
            {
                "produto_id": str(produto.id),
                "nome": produto.nome,
                "quantidade": _texto(linha.quantidade) or "0",
                "unidade": linha.unidade,
                "percentual_padeiro": None,
                "preparo": not produto.uso_venda,
            }
        )
    ultimo_fornecedor = None
    entrada = db.scalar(
        select(Entrada)
        .join(EntradaLinha, EntradaLinha.entrada_id == Entrada.id)
        .join(ItemEstoque, ItemEstoque.id == EntradaLinha.item_id)
        .where(ItemEstoque.ingrediente_id == ing.id)
        .order_by(Entrada.data.desc(), Entrada.criada_em.desc())
    )
    if entrada is not None:
        ultimo_fornecedor = entrada.fornecedor
    primeiro = vence_primeiro([lv for lv in vis.lotes_do_ingrediente(ing.id) if lv.saldo > 0])
    return {
        "id": str(ing.id),
        "nome": ing.nome,
        "lotes": lotes,
        "saldo": _texto(vis.saldo_do_ingrediente(ing.id)) or "0",
        "unidade": ing.unidade_base,
        "custo_medio": _custo_apresentado(custo_de_lotes(vis, ing.id), ing.unidade_base),
        "vence_primeiro": primeiro.isoformat() if primeiro else None,
        "usado_em": usados,
        "cadastro": {
            "unidade_base": ing.unidade_base,
            "fator_correcao": _texto(ing.fator_correcao),
            "densidade_g_ml": _texto(ing.densidade_g_ml),
            "peso_unidade_g": _texto(ing.peso_unidade_g),
            "fornecedor_principal": ultimo_fornecedor,
        },
    }


def gravar_conversao(ctx: Contexto, ingrediente_id: UUID, dados: dict) -> None:
    ing = ctx.db.get(Ingrediente, ingrediente_id)
    if ing is None:
        raise ErroDeDominio("ingrediente_inexistente", "Esse ingrediente não existe.", status=404)
    if "fator_correcao" in dados:
        ing.fator_correcao = _decimal_positivo(dados.get("fator_correcao"), minimo=Decimal(1))
    if "densidade_g_ml" in dados:
        ing.densidade_g_ml = _decimal_positivo(dados.get("densidade_g_ml"))
    if "peso_unidade_g" in dados:
        ing.peso_unidade_g = _decimal_positivo(dados.get("peso_unidade_g"))
    ctx.db.flush()


# ---------------------------------------------------------------- kits


def _composicao(db: Session, kit: Produto, contas: dict) -> list[dict]:
    from app.domain.custos_preco import conta_comprado

    saida = []
    for peca in db.scalars(select(KitItem).where(KitItem.kit_id == kit.id).order_by(KitItem.ordem)):
        alvo = db.get(Produto, peca.item_id)
        if alvo is None:
            continue
        if alvo.modalidade == "comprado":
            cv, _ = conta_comprado(db, alvo)
            ct = cv
            tipo = "comprado"
        elif alvo.uso_venda:
            cv, ct, _ = contas.get(alvo.id, (None, None, True))
            tipo = "venda"
        else:
            cv, ct, _ = contas.get(alvo.id, (None, None, True))
            tipo = "preparo"
        qtd = Decimal(peca.quantidade)
        custo = None if cv is None else qtd * cv
        saida.append(
            {
                "item_id": str(alvo.id),
                "nome": alvo.nome,
                "tipo": tipo,
                "quantidade": _texto(qtd) or "0",
                "custo_unidade": _texto(cv),
                "custo": _texto(custo),
            }
        )
    return saida


def _contas(db, org, loja) -> dict:
    from app.domain.custos_preco import visao

    quadro = visao(db, org.id, loja, fonte_loja=bool(org.fonte_loja))
    contas = {}
    for linha in quadro["produtos"]:
        if linha.get("modalidade") == "kit":
            continue
        contas[UUID(linha["produto_id"])] = (
            None if linha.get("custo_variavel") is None else Decimal(str(linha["custo_variavel"])),
            None if linha.get("custo_total") is None else Decimal(str(linha["custo_total"])),
            bool(linha.get("custo_parcial")),
        )
    return contas, quadro


def montar_kit(db: Session, kit: Produto, org: Organizacao, loja) -> dict:
    from app.domain.ficha import _moeda, _texto as texto_ficha

    contas, quadro = _contas(db, org, loja)
    linha = next((p for p in quadro["produtos"] if p["produto_id"] == str(kit.id)), None) or {}
    composicao = _composicao(db, kit, contas)
    familia = db.get(Familia, kit.familia_id) if kit.familia_id else None
    return {
        "id": str(kit.id),
        "nome": kit.nome,
        "familia_id": str(kit.familia_id) if kit.familia_id else None,
        "composicao": composicao,
        "custos_unidade": {
            "ingredientes": texto_ficha(linha.get("custo_variavel")),
            "fixo_por_kg": None,
            "fixo_rateado": texto_ficha(linha.get("rateio")),
            "embalagem": texto_ficha(kit.custo_embalagem) or "0",
            "outros": texto_ficha(kit.custo_outros) or "0",
            "total": texto_ficha(linha.get("custo_total")),
        },
        "precos": {
            "balcao": {
                "regra": None
                if not linha.get("regra")
                else {"tipo": linha["regra"]["tipo"], "valor": texto_ficha(linha["regra"].get("valor")) or "0"},
                "origem": linha.get("regra_origem"),
                "sugerido": _moeda(linha.get("preco_sugerido")),
                "praticado": _moeda((linha.get("preco_proprio") or {}).get("valor") if isinstance(linha.get("preco_proprio"), dict) else linha.get("preco_manual")),
                "praticado_origem": (linha.get("preco_proprio") or {}).get("origem") if isinstance(linha.get("preco_proprio"), dict) else None,
                "resultado": None,
                "margem_real": None,
            },
            "revenda": None
            if not linha.get("regra_revenda") and linha.get("preco_revenda_manual") is None
            else {
                "regra": None
                if not linha.get("regra_revenda")
                else {
                    "tipo": linha["regra_revenda"]["tipo"],
                    "valor": texto_ficha(linha["regra_revenda"].get("valor")) or "0",
                },
                "origem": linha.get("regra_revenda_origem"),
                "sugerido": _moeda(linha.get("preco_revenda_sugerido")),
                "praticado": _moeda(linha.get("preco_revenda_manual")),
                "praticado_origem": "manual" if linha.get("preco_revenda_manual") is not None else None,
                "resultado": None,
                "margem_real": None,
            },
        },
        "_familia": familia.nome if familia else None,
    }


def ficha_do_kit(db: Session, org: Organizacao, produto: Produto, loja) -> dict:
    corpo = montar_kit(db, produto, org, loja)
    return {
        "produto": {
            "id": str(produto.id),
            "nome": produto.nome,
            "familia": corpo.pop("_familia"),
            "tipo": "venda",
        },
        "versao": {"numero": None, "tem_rascunho": False},
        "totais": {"custo_parcial": False, "custo_ingredientes": corpo["custos_unidade"]["ingredientes"]},
        "linhas": [],
        "composicao": corpo["composicao"],
        "hidratacao": None,
        "rendimento": {
            "perda_processo_pct": None,
            "perda_processo_g": None,
            "massa_dividir_g": None,
            "sobra_g": None,
            "pecas": None,
            "massa_peca_g": None,
            "perda_coccao_pct": None,
            "peso_final_peca_g": None,
            "gramas": None,
        },
        "custos_unidade": corpo["custos_unidade"],
        "precos": corpo["precos"],
        "modo_de_preparo": [],
        "escala": None,
    }


def obter_kit(db: Session, kit_id: UUID, org: Organizacao, loja) -> dict:
    kit = db.get(Produto, kit_id)
    if kit is None or not kit.ativo or kit.modalidade != "kit":
        raise ErroDeDominio("kit_inexistente", "Esse kit não existe.", status=404)
    corpo = montar_kit(db, kit, org, loja)
    corpo.pop("_familia", None)
    return corpo


def _validar_itens(db: Session, kit_id: UUID | None, itens: list[dict]) -> list[tuple[Produto, Decimal]]:
    if not itens:
        raise ErroDeDominio("kit_vazio", "O kit precisa de ao menos um item.")
    prontos = []
    vistos = set()
    for bruto in itens:
        item = db.get(Produto, bruto["item_id"])
        if item is None or not item.ativo:
            raise ErroDeDominio("item_inexistente", "Um item do kit não existe.")
        if item.modalidade == "kit" or (kit_id is not None and item.id == kit_id):
            raise ErroDeDominio("kit_dentro_de_kit", "Um kit não pode conter outro kit.")
        if item.modalidade not in ("produzido", "comprado"):
            raise ErroDeDominio("item_invalido", "O item do kit precisa ser produzido ou comprado.")
        if item.id in vistos:
            raise ErroDeDominio("item_repetido", "Cada item entra uma vez no kit.")
        vistos.add(item.id)
        qtd = Decimal(str(bruto["quantidade"]))
        if qtd <= 0:
            raise ErroDeDominio("quantidade_invalida", "A quantidade precisa ser maior que zero.")
        prontos.append((item, qtd))
    return prontos


def _trocar_itens(db: Session, kit: Produto, itens: list[dict]) -> None:
    prontos = _validar_itens(db, kit.id, itens)
    for antiga in db.scalars(select(KitItem).where(KitItem.kit_id == kit.id)):
        db.delete(antiga)
    db.flush()
    for ordem, (item, qtd) in enumerate(prontos, start=1):
        db.add(KitItem(kit_id=kit.id, item_id=item.id, quantidade=qtd, ordem=ordem))
    db.flush()


def criar_kit(ctx: Contexto, dados: dict, org: Organizacao, loja) -> dict:
    conferir_limite_receitas(ctx.db, org)
    nome = " ".join(str(dados.get("nome") or "").split())
    if not nome:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao kit.")
    familia_id = dados.get("familia_id")
    if familia_id is not None and ctx.db.get(Familia, familia_id) is None:
        raise ErroDeDominio("familia_inexistente", "Essa família não existe.", status=404)
    kit = Produto(
        nome=nome,
        nome_normalizado=normalizar(nome),
        modalidade="kit",
        uso_venda=True,
        uso_componente=False,
        familia_id=familia_id,
        unidade_venda="un",
        ativo=True,
    )
    ctx.db.add(kit)
    ctx.db.flush()
    _trocar_itens(ctx.db, kit, dados.get("itens") or [])
    return obter_kit(ctx.db, kit.id, org, loja)


def editar_kit(ctx: Contexto, kit_id: UUID, dados: dict, org: Organizacao, loja) -> dict:
    kit = ctx.db.get(Produto, kit_id)
    if kit is None or kit.modalidade != "kit":
        raise ErroDeDominio("kit_inexistente", "Esse kit não existe.", status=404)
    if "nome" in dados and dados["nome"] is not None:
        nome = " ".join(str(dados["nome"]).split())
        if not nome:
            raise ErroDeDominio("nome_vazio", "Dê um nome ao kit.")
        kit.nome = nome
        kit.nome_normalizado = normalizar(nome)
    if "familia_id" in dados:
        familia_id = dados.get("familia_id")
        if familia_id is not None and ctx.db.get(Familia, familia_id) is None:
            raise ErroDeDominio("familia_inexistente", "Essa família não existe.", status=404)
        kit.familia_id = familia_id
    if "itens" in dados and dados["itens"] is not None:
        _trocar_itens(ctx.db, kit, dados["itens"])
    ctx.db.flush()
    return obter_kit(ctx.db, kit.id, org, loja)
