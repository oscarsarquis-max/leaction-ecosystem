"""Ingredientes: lista, detalhe, criação, edição, ajuste de saldo e junção; e os locais."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import String, cast, func, or_, select

from app.domain import custos
from app.domain import estoque as est
from app.domain.busca import (
    ingredientes_parecidos,
    motivo_parecido,
    nome_bate_em_outro,
    se_contradizem,
)
from app.domain.contexto import Contexto
from app.domain.errors import ErroDeDominio
from app.domain.normalizacao import normalizar
from app.domain.umidade import ler_agua_pct, sugerida, texto_pct
from app.domain.verificacoes import e_agua, e_farinha
from app.models.estoque import (
    CATEGORIA_PADRAO,
    CATEGORIAS_INGREDIENTE,
    CorrecaoCusto,
    EntradaLinha,
    Ingrediente,
    ItemEstoque,
    Local,
    Lote,
    Movimento,
    ParecidoDistinto,
    ReferenciaUmidade,
    TrocaIngrediente,
)
from app.models.gigio import GigioSugestao, PadraoPadaria
from app.models.produtos import Produto, Receita, ReceitaLinha, ReceitaVersao
from app.models.usuarios import Usuario

MAX_APELIDOS = 20
MAX_PARECIDOS = 3
PREFIXO_REATIVACAO = "Reativado como ingrediente separado"
_AUSENTE = object()


def _ingrediente(db, ingrediente_id: UUID) -> Ingrediente:
    ing = db.scalar(select(Ingrediente).where(Ingrediente.id == ingrediente_id))
    if ing is None:
        raise ErroDeDominio("ingrediente_inexistente", "Esse ingrediente não existe.", status=404)
    return ing


# ---------------------------------------------------------------- leitura


def _referencias(db) -> list[ReferenciaUmidade]:
    return list(db.scalars(select(ReferenciaUmidade)))


def papel_da_agua(ing: Ingrediente) -> str | None:
    """A mesma ordem do cálculo: preparo, água inteira, farinha seca, ou teor livre."""
    if ing.produto_id is not None:
        return "preparo"
    if e_agua(ing.nome, ing.categoria):
        return "agua"
    if e_farinha(ing.nome, ing.categoria):
        return "farinha"
    return None


def _agua_sugerida(ing: Ingrediente, referencias: list[ReferenciaUmidade]) -> dict | None:
    if ing.agua_pct is not None or ing.produto_id is not None:
        return None
    if e_agua(ing.nome, ing.categoria) or e_farinha(ing.nome, ing.categoria):
        return None
    return sugerida(ing.nome, referencias)


def linha_do_ingrediente(
    visao: est.Visao, ing: Ingrediente, hoje: date, referencias: list[ReferenciaUmidade] | None = None
) -> dict:
    lotes = visao.lotes_do_ingrediente(ing.id)
    saldo = visao.saldo_do_ingrediente(ing.id)
    primeiro = est.vence_primeiro(lotes)
    limite = hoje + timedelta(days=est.JANELA_VALIDADE_DIAS)
    return {
        "id": ing.id,
        "nome": ing.nome,
        "unidade_base": ing.unidade_base,
        "categoria": ing.categoria,
        "apelidos": list(ing.apelidos or []),
        "ativo": ing.ativo,
        "saldo": float(saldo),
        "itens": len(itens := visao.itens_do_ingrediente(ing.id)),
        "itens_nomes": [i.nome for i in sorted(itens, key=lambda x: x.nome.lower())],
        "lotes": sum(1 for lv in lotes if lv.saldo > 0),
        "lotes_codigos": [lv.lote.codigo for lv in lotes],
        "vence_primeiro": primeiro,
        "vence_em_7_dias": primeiro is not None and primeiro <= limite,
        "agua_pct": texto_pct(ing.agua_pct),
        "agua_fonte": ing.agua_fonte,
        "agua_papel": papel_da_agua(ing),
        "agua_sugerida": None if referencias is None else _agua_sugerida(ing, referencias),
    }


def listar_ingredientes(db, hoje: date, filtro: str, categoria: str | None = None) -> dict:
    visao = est.carregar_visao(db)
    referencias = _referencias(db)
    linhas = [
        linha_do_ingrediente(visao, i, hoje, referencias) for i in visao.ingredientes.values() if i.ativo
    ]
    linhas.sort(key=lambda x: x["nome"].lower())
    por_categoria: dict[str, int] = {}
    for x in linhas:
        por_categoria[x["categoria"]] = por_categoria.get(x["categoria"], 0) + 1
    categorias = [
        {"nome": c, "total": por_categoria[c]} for c in CATEGORIAS_INGREDIENTE if c in por_categoria
    ]
    if categoria:
        linhas = [x for x in linhas if x["categoria"] == categoria]
    if filtro == "com_saldo":
        linhas = [x for x in linhas if x["saldo"] > 0]
    elif filtro == "sem_saldo":
        linhas = [x for x in linhas if x["saldo"] <= 0]
    elif filtro == "vence7":
        linhas = [x for x in linhas if x["vence_em_7_dias"]]
    from app.domain.producao import apresentar_minimo, quadro_reposicao

    quadro = quadro_reposicao(db, hoje)
    for linha in linhas:
        item = quadro.get(linha["id"]) or {"total": Decimal(0), "avisos": []}
        ingrediente = visao.ingredientes[linha["id"]]
        saldo = visao.saldo_do_ingrediente(linha["id"])
        campos = apresentar_minimo(ingrediente, item["total"], saldo, item["avisos"])
        linha["minimo"] = campos["minimo"]
        linha["abaixo_minimo"] = campos["abaixo_minimo"]
    pares = [
        {
            "a": {"id": a.id, "nome": a.nome},
            "b": {"id": b.id, "nome": b.nome},
            "unidade_base": a.unidade_base,
            "motivo": motivo_parecido(visao, a, b),
        }
        for a, b in est.pares_parecidos(visao)
        if not se_contradizem(a, b)
    ]
    return {"ingredientes": linhas, "pares_parecidos": pares, "categorias": categorias}


def detalhe_ingrediente(db, ingrediente_id: UUID, hoje: date) -> dict:
    visao = est.carregar_visao(db)
    ing = visao.ingredientes.get(ingrediente_id)
    if ing is None:
        raise ErroDeDominio("ingrediente_inexistente", "Esse ingrediente não existe.", status=404)
    lotes = visao.lotes_do_ingrediente(ing.id)
    custo, com_custo, com_saldo = est.custo_medio_base(lotes)
    locais = {lc.id: lc.nome for lc in db.scalars(select(Local))}
    itens = visao.itens_do_ingrediente(ing.id)
    saldo_por_item = {
        i.id: sum((lv.saldo for lv in lotes if lv.item.id == i.id), est.ZERO) for i in itens
    }

    consulta = (
        select(Movimento)
        .where(
            (Movimento.item_id.in_([i.id for i in itens]))
            | (Movimento.ingrediente_destino_id == ing.id)
            | (Movimento.ingrediente_origem_id == ing.id)
        )
        .order_by(Movimento.criado_em.desc())
        .limit(60)
    )
    codigos = {lv.lote.id: lv.lote.codigo for lv in visao.lotes}
    movimentos_lista = list(db.scalars(consulta))
    trocas = {
        t.movimento_id
        for t in db.scalars(
            select(TrocaIngrediente).where(
                TrocaIngrediente.movimento_id.in_([m.id for m in movimentos_lista])
            )
        )
    }
    movimentos = [
        {
            "id": m.id,
            "troca": m.id in trocas,
            "reativacao": (m.motivo or "").startswith(PREFIXO_REATIVACAO),
            "tipo": m.tipo,
            "quando": m.criado_em,
            "quantidade_base": float(m.quantidade_base),
            "motivo": m.motivo,
            "lote": codigos.get(m.lote_id) if m.lote_id else None,
            "item": visao.itens[m.item_id].nome if m.item_id in visao.itens else None,
            "de": visao.ingredientes[m.ingrediente_origem_id].nome
            if m.ingrediente_origem_id in visao.ingredientes
            else None,
            "para": visao.ingredientes[m.ingrediente_destino_id].nome
            if m.ingrediente_destino_id in visao.ingredientes
            else None,
        }
        for m in movimentos_lista
    ]
    comprada = {
        lote_id: Decimal(total or 0)
        for lote_id, total in db.execute(
            select(EntradaLinha.lote_id, func.sum(EntradaLinha.quantidade_base))
            .where(EntradaLinha.lote_id.in_([lv.lote.id for lv in lotes]))
            .group_by(EntradaLinha.lote_id)
        )
    }
    nomes_de_usuario = {i: n for i, n in db.execute(select(Usuario.id, Usuario.nome))}
    codigo_do_lote = {lv.lote.id: (lv.lote.codigo, lv.item.nome) for lv in lotes}
    correcoes = [
        {
            "id": c.id,
            "quando": c.criado_em,
            "quem": nomes_de_usuario.get(c.usuario_id),
            "lote": codigo_do_lote[c.lote_id][0],
            "item": codigo_do_lote[c.lote_id][1],
            "modo": c.modo,
            "valor_pago": float(c.valor_pago) if c.valor_pago is not None else None,
            "custo_antes": float(c.custo_antes) if c.custo_antes is not None else None,
            "custo_depois": float(c.custo_depois),
            "quantidade_base": float(c.quantidade_base),
            "motivo": c.motivo,
        }
        for c in db.scalars(
            select(CorrecaoCusto)
            .where(CorrecaoCusto.lote_id.in_([lv.lote.id for lv in lotes]))
            .order_by(CorrecaoCusto.criado_em.desc())
            .limit(30)
        )
    ]
    vence7 = hoje + timedelta(days=est.JANELA_VALIDADE_DIAS)
    recentes = custos.correcoes_recentes(db, [lv.lote.id for lv in lotes])
    return {
        **linha_do_ingrediente(visao, ing, hoje, _referencias(db)),
        "custo_medio_base": float(custo) if custo is not None else None,
        "lotes_com_custo": com_custo,
        "lotes_com_saldo": com_saldo,
        "itens_detalhe": [
            {
                "id": i.id,
                "nome": i.nome,
                "marca": i.marca,
                "unidade_controle": i.unidade_controle,
                "conteudo_embalagem": float(i.conteudo_embalagem)
                if i.conteudo_embalagem is not None
                else None,
                "saldo": float(saldo_por_item[i.id]),
            }
            for i in sorted(itens, key=lambda x: x.nome.lower())
        ],
        "lotes_detalhe": [
            {
                "id": lv.lote.id,
                "item_id": lv.item.id,
                "codigo": lv.lote.codigo,
                "item": lv.item.nome,
                "marca": lv.item.marca,
                "local": locais.get(lv.lote.local_id, "—"),
                "validade": lv.lote.validade,
                "sem_validade": lv.lote.sem_validade,
                "saldo": float(lv.saldo),
                "custo_unidade_base": float(lv.lote.custo_unidade_base)
                if lv.lote.custo_unidade_base is not None
                else None,
                "quantidade_comprada_base": float(comprada.get(lv.lote.id, est.ZERO)),
                "valor_do_lote": (
                    float(v)
                    if (v := custos.valor_do_lote(lv.lote.custo_unidade_base, comprada.get(lv.lote.id, est.ZERO)))
                    is not None
                    else None
                ),
                "vence_em_7_dias": lv.saldo > 0
                and lv.lote.validade is not None
                and lv.lote.validade <= vence7,
                **custos.resumo_correcao(recentes.get(lv.lote.id)),
            }
            for lv in sorted(
                lotes,
                key=lambda x: (x.saldo <= 0, x.lote.validade is None, x.lote.validade or date.max),
            )
        ],
        "movimentos": movimentos,
        "correcoes_custo": correcoes,
        "juntado_em_id": ing.juntado_em_id,
        **_minimo_do_detalhe(db, ing, hoje, visao.saldo_do_ingrediente(ing.id)),
    }


def _minimo_do_detalhe(db, ing: Ingrediente, hoje: date, saldo: Decimal) -> dict:
    from app.domain.producao import apresentar_minimo, quadro_reposicao

    item = quadro_reposicao(db, hoje).get(ing.id) or {"total": Decimal(0), "avisos": []}
    return apresentar_minimo(ing, item["total"], saldo, item["avisos"])


def salvar_reposicao(db, ingrediente_id: UUID, reposicao_dias: int | None, minimo_manual: Decimal | None) -> None:
    ing = _ingrediente(db, ingrediente_id)
    if reposicao_dias is not None and not 1 <= int(reposicao_dias) <= 90:
        raise ErroDeDominio("reposicao_invalida", "O prazo de reposição fica entre 1 e 90 dias.")
    if minimo_manual is not None and minimo_manual < 0:
        raise ErroDeDominio("minimo_invalido", "O mínimo à mão não pode ser negativo.")
    ing.reposicao_dias = reposicao_dias
    ing.minimo_manual = minimo_manual
    db.flush()


# ---------------------------------------------------------------- escrita


def _limpar_apelidos(apelidos: list[str] | None, nome: str) -> list[str]:
    """Apelidos sem vazios, sem repetição e sem o próprio nome (comparados sem acento/caixa)."""
    vistos = {normalizar(nome)}
    saida: list[str] = []
    for bruto in apelidos or []:
        texto = " ".join((bruto or "").split())
        chave = normalizar(texto)
        if not chave or chave in vistos:
            continue
        if len(texto) > 120:
            raise ErroDeDominio("apelido_longo", "Cada apelido tem no máximo 120 letras.")
        vistos.add(chave)
        saida.append(texto)
    if len(saida) > MAX_APELIDOS:
        raise ErroDeDominio("apelidos_demais", f"Use no máximo {MAX_APELIDOS} apelidos.")
    return saida


def _conferir_categoria(categoria: str) -> str:
    if categoria not in CATEGORIAS_INGREDIENTE:
        raise ErroDeDominio("categoria_invalida", "Escolha uma categoria da lista.")
    return categoria


def _resumo(i: Ingrediente) -> dict:
    return {
        "id": str(i.id),
        "nome": i.nome,
        "categoria": i.categoria,
        "unidade_base": i.unidade_base,
    }


def criar_ingrediente(
    ctx: Contexto,
    nome: str,
    unidade_base: str,
    *,
    categoria: str = CATEGORIA_PADRAO,
    apelidos: list[str] | None = None,
    confirmado_inexistente: bool = False,
) -> Ingrediente:
    """Cadastra um ingrediente SÓ depois de ter certeza de que ele não existe.

    - mesmo nome (normalizado): 409 `ja_existe`, devolvendo o existente;
    - algum parecido: 409 `ingrediente_parecido` até vir `confirmado_inexistente`, que grava quem
      confirmou e quando.
    """
    db = ctx.db
    nome = " ".join(nome.split())
    nome_n = normalizar(nome)
    if not nome_n:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao ingrediente.")
    categoria = _conferir_categoria(categoria)
    apelidos = _limpar_apelidos(apelidos, nome)
    igual = db.scalar(select(Ingrediente).where(Ingrediente.nome_normalizado == nome_n))
    if igual is not None:
        if not igual.ativo:
            _recusar_inativo(db, igual, status=409)
        raise ErroDeDominio(
            "ja_existe",
            f"Já existe o ingrediente “{igual.nome}”.",
            status=409,
            existente=_resumo(igual),
        )
    visao = est.carregar_visao(db)
    # Nome exatamente igual a apelido ou item de outro ativo também é ja_existe.
    bate = nome_bate_em_outro(visao, nome)
    if bate is not None:
        raise ErroDeDominio(
            "ja_existe",
            f"Já existe o ingrediente “{bate.nome}”.",
            status=409,
            existente=_resumo(bate),
        )
    parecidos = ingredientes_parecidos(visao, nome, apelidos)
    if parecidos and not confirmado_inexistente:
        raise ErroDeDominio(
            "ingrediente_parecido",
            "Já existe algo parecido com isso. Use o existente ou confirme que não existe.",
            status=409,
            parecidos=[_resumo(p) for p, _pontos in parecidos[:MAX_PARECIDOS]],
        )
    ing = Ingrediente(
        nome=nome,
        nome_normalizado=nome_n,
        unidade_base=unidade_base,
        categoria=categoria,
        apelidos=apelidos,
    )
    if confirmado_inexistente:
        ing.confirmado_inexistente_por = ctx.principal.usuario_id
        ing.confirmado_inexistente_em = datetime.now(UTC)
    db.add(ing)
    db.flush()
    # Confirmar "não existe" cria o ingrediente; não afirma que são diferentes. O par continua apontado
    # na tela Ingredientes até alguém juntar ou marcar "São diferentes" (marcar_distintos).
    return ing


def editar_ingrediente(
    ctx: Contexto,
    ingrediente_id: UUID,
    nome: str | None,
    unidade_base: str | None,
    categoria: str | None = None,
    apelidos: list[str] | None = None,
    agua_pct=_AUSENTE,
    agua_fonte=_AUSENTE,
) -> Ingrediente:
    db = ctx.db
    ing = _ingrediente(db, ingrediente_id)
    mudou_nome = False
    mudou_apelidos = False
    if nome is not None:
        nome = " ".join(nome.split())
        nome_n = normalizar(nome)
        if not nome_n:
            raise ErroDeDominio("nome_vazio", "Dê um nome ao ingrediente.")
        outro = db.scalar(
            select(Ingrediente).where(
                Ingrediente.nome_normalizado == nome_n, Ingrediente.id != ing.id
            )
        )
        if outro is not None:
            raise ErroDeDominio(
                "ja_existe",
                f"Já existe o ingrediente “{outro.nome}”.",
                status=409,
                existente=_resumo(outro),
            )
        visao_nome = est.carregar_visao(db)
        bate = nome_bate_em_outro(visao_nome, nome, ignorar_id=ing.id)
        if bate is not None:
            raise ErroDeDominio(
                "ja_existe",
                f"Já existe o ingrediente “{bate.nome}”.",
                status=409,
                existente=_resumo(bate),
            )
        if nome_n != ing.nome_normalizado:
            mudou_nome = True
        ing.nome, ing.nome_normalizado = nome, nome_n
    if categoria is not None:
        ing.categoria = _conferir_categoria(categoria)
    if apelidos is not None:
        novos = _limpar_apelidos(apelidos, ing.nome)
        if novos != list(ing.apelidos or []):
            mudou_apelidos = True
        ing.apelidos = novos
    elif nome is not None:
        ing.apelidos = _limpar_apelidos(ing.apelidos, ing.nome)
    if mudou_nome or mudou_apelidos:
        visao = est.carregar_visao(db)
        parecidos = [
            (p, pts)
            for p, pts in ingredientes_parecidos(
                visao, ing.nome, ing.apelidos or [], ignorar_id=ing.id
            )
            if p.id != ing.id
        ]
        if parecidos:
            raise ErroDeDominio(
                "ingrediente_parecido",
                "Já existe algo parecido com isso. Use o existente ou confirme que não existe.",
                status=409,
                parecidos=[_resumo(p) for p, _pontos in parecidos[:MAX_PARECIDOS]],
            )
    if unidade_base is not None and unidade_base != ing.unidade_base:
        visao = est.carregar_visao(db)
        if visao.itens_do_ingrediente(ing.id):
            raise ErroDeDominio(
                "unidade_base_travada",
                "Este ingrediente já tem itens. A unidade base não pode mudar (massa não vira volume).",
            )
        ing.unidade_base = unidade_base
    if agua_pct is not _AUSENTE:
        ing.agua_pct = ler_agua_pct(agua_pct)
        if ing.agua_pct is None and agua_fonte is _AUSENTE:
            ing.agua_fonte = None
    if agua_fonte is not _AUSENTE:
        ing.agua_fonte = None if agua_fonte is None else str(agua_fonte).strip() or None
    ing.atualizado_em = datetime.now(UTC)
    db.flush()
    return ing


def completar_juntados(db, juntados: list[dict], fuso: str) -> list[dict]:
    """Acrescenta o dia da junção (no fuso da padaria) a cada inativo que a busca achou."""
    saida = []
    for bruto in juntados:
        ing = db.get(Ingrediente, bruto["id"])
        if ing is None or ing.ativo:
            continue
        saida.append(ficha_inativo(db, ing, fuso))
    return saida


def ficha_inativo(db, ing: Ingrediente, fuso: str = "America/Sao_Paulo") -> dict:
    destino = db.get(Ingrediente, ing.juntado_em_id) if ing.juntado_em_id else None
    quando = db.scalar(
        select(func.min(Movimento.criado_em)).where(
            Movimento.tipo == "juncao",
            Movimento.ingrediente_origem_id == ing.id,
            or_(Movimento.motivo.is_(None), ~Movimento.motivo.startswith(PREFIXO_REATIVACAO)),
        )
    )
    dia = quando.astimezone(ZoneInfo(fuso)).date().isoformat() if quando is not None else None
    return {
        "id": str(ing.id),
        "nome": ing.nome,
        "destino_id": str(destino.id) if destino is not None else None,
        "destino_nome": destino.nome if destino is not None else None,
        "juntado_em": dia,
    }


def _recusar_inativo(db, ing: Ingrediente, *, status: int) -> None:
    ficha = ficha_inativo(db, ing)
    destino = ficha["destino_nome"]
    if destino:
        mensagem = (
            f"“{ing.nome}” foi juntado a “{destino}”. "
            "Reative para usá-lo separado; os itens continuam onde estão."
        )
    else:
        mensagem = f"“{ing.nome}” está inativo. Reative para usá-lo de novo."
    raise ErroDeDominio("ingrediente_inativo", mensagem, status=status, reativar=ficha)


def reativar(ctx: Contexto, ingrediente_id: UUID, motivo: str) -> Ingrediente:
    """Devolve o ingrediente à lista. Não move item nenhum de volta: a troca continua manual.

    O motivo e quem reativou ficam num movimento de junção (quantidade zero), com o destino de antes.
    """
    db = ctx.db
    motivo = " ".join((motivo or "").split())
    if len(motivo) < 3:
        raise ErroDeDominio("motivo_obrigatorio", "Diga o motivo para reativar.")
    ing = db.scalar(select(Ingrediente).where(Ingrediente.id == ingrediente_id).with_for_update())
    if ing is None:
        raise ErroDeDominio("ingrediente_inexistente", "Esse ingrediente não existe.", status=404)
    if ing.ativo:
        raise ErroDeDominio("ja_ativo", f"“{ing.nome}” já está disponível.")
    estava = ing.juntado_em_id or ing.id
    db.add(
        Movimento(
            tipo="juncao",
            item_id=None,
            lote_id=None,
            quantidade_base=Decimal(0),
            motivo=f"{PREFIXO_REATIVACAO}: {motivo}",
            ingrediente_origem_id=estava,
            ingrediente_destino_id=ing.id,
            usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
        )
    )
    ing.ativo = True
    ing.juntado_em_id = None
    ing.atualizado_em = datetime.now(UTC)
    db.flush()
    return ing


def marcar_distintos(ctx: Contexto, a_id: UUID, b_id: UUID) -> None:
    db = ctx.db
    a, b = _ingrediente(db, a_id), _ingrediente(db, b_id)
    menor, maior = est.par_ordenado(a.id, b.id)
    ja = db.scalar(
        select(ParecidoDistinto).where(
            ParecidoDistinto.tipo == "ingrediente",
            ParecidoDistinto.id_menor == menor,
            ParecidoDistinto.id_maior == maior,
        )
    )
    if ja is None:
        db.add(
            ParecidoDistinto(
                tipo="ingrediente",
                id_menor=menor,
                id_maior=maior,
                usuario_id=ctx.principal.usuario_id,
            )
        )  # type: ignore[arg-type]
        db.flush()


def ajustar_saldo(
    ctx: Contexto, ingrediente_id: UUID, lote_id: UUID, saldo_contado_base: Decimal, motivo: str
) -> Movimento:
    """Leva o saldo do lote ao valor contado, por um movimento de ajuste (nunca editando o passado)."""
    db = ctx.db
    ing = _ingrediente(db, ingrediente_id)
    motivo = motivo.strip()
    if len(motivo) < 3:
        raise ErroDeDominio("motivo_obrigatorio", "Diga o motivo do ajuste.")
    if saldo_contado_base < 0:
        raise ErroDeDominio("saldo_negativo", "O saldo contado não pode ser negativo.")
    lote = db.scalar(select(Lote).where(Lote.id == lote_id).with_for_update())
    if lote is None:
        raise ErroDeDominio("lote_inexistente", "Esse lote não existe.", status=404)
    visao = est.carregar_visao(db)
    item = visao.itens[lote.item_id]
    if item.ingrediente_id != ing.id:
        raise ErroDeDominio("lote_de_outro_ingrediente", "Esse lote não é deste ingrediente.")
    atual = next(lv.saldo for lv in visao.lotes if lv.lote.id == lote.id)
    delta = saldo_contado_base - atual
    if delta == 0:
        raise ErroDeDominio("sem_diferenca", "O saldo contado é igual ao atual. Nada a ajustar.")
    movimento = Movimento(
        tipo="ajuste",
        item_id=item.id,
        lote_id=lote.id,
        quantidade_base=delta,
        motivo=motivo,
        usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
    )
    db.add(movimento)
    db.flush()
    return movimento


def juntar(ctx: Contexto, mantem_id: UUID, remove_id: UUID, *, motivo: str = "") -> Ingrediente:
    """Move os itens do ingrediente `remove` para o `mantem` e inativa o vazio. Nada é apagado."""
    db = ctx.db
    if mantem_id == remove_id:
        raise ErroDeDominio("mesmo_ingrediente", "Escolha dois ingredientes diferentes.")
    mantem, remove = _ingrediente(db, mantem_id), _ingrediente(db, remove_id)
    if se_contradizem(mantem, remove):
        raise ErroDeDominio(
            "qualificadores_diferentes",
            f"“{mantem.nome}” e “{remove.nome}” não são o mesmo ingrediente. "
            "Não dá para juntar o que se contradiz, como 00 e 0, ou seco e fresco.",
        )
    if not mantem.ativo or not remove.ativo:
        raise ErroDeDominio("ingrediente_inativo", "Só dá para juntar ingredientes ativos.")
    if mantem.unidade_base != remove.unidade_base:
        raise ErroDeDominio(
            "unidade_incompativel",
            f"“{mantem.nome}” é em {mantem.unidade_base} e “{remove.nome}” é em {remove.unidade_base}. Não dá para juntar: massa não vira volume.",
        )
    visao = est.carregar_visao(db)
    nota = motivo.strip() or f"Junção: “{remove.nome}” passou para “{mantem.nome}”"
    itens = visao.itens_do_ingrediente(remove.id)
    for item in itens:
        item.ingrediente_id = mantem.id
        db.add(
            Movimento(
                tipo="juncao",
                item_id=item.id,
                lote_id=None,
                quantidade_base=Decimal(0),
                motivo=nota,
                ingrediente_origem_id=remove.id,
                ingrediente_destino_id=mantem.id,
                usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
            )
        )
    if not itens:
        db.add(
            Movimento(
                tipo="juncao",
                item_id=None,
                lote_id=None,
                quantidade_base=Decimal(0),
                motivo=nota,
                ingrediente_origem_id=remove.id,
                ingrediente_destino_id=mantem.id,
                usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
            )
        )
    remove.ativo = False
    remove.juntado_em_id = mantem.id
    db.flush()
    return mantem


def trocar_ingrediente(
    ctx: Contexto, item_id: UUID, novo_ingrediente_id: UUID, motivo: str
) -> Ingrediente:
    """Liga o item a OUTRO ingrediente (o que estava errado), levando os lotes e o saldo.

    Nada é apagado nem renomeado: os lotes e os movimentos do item ficam como estão (o saldo de um
    ingrediente é a soma dos seus itens), um movimento de junção (quantidade 0) registra a passagem nos
    dois ingredientes e um registro guarda quem, quando e por quê. Só entre ingredientes na mesma unidade
    base (massa não vira volume). Quem decide a troca é uma pessoa: nada troca sozinho.
    """
    db = ctx.db
    motivo = " ".join((motivo or "").split())
    if len(motivo) < 3:
        raise ErroDeDominio("motivo_obrigatorio", "Diga o motivo da troca.")
    item = db.scalar(select(ItemEstoque).where(ItemEstoque.id == item_id).with_for_update())
    if item is None:
        raise ErroDeDominio("item_inexistente", "Esse item não existe.", status=404)
    antigo = _ingrediente(db, item.ingrediente_id)
    novo = _ingrediente(db, novo_ingrediente_id)
    if novo.id == antigo.id:
        raise ErroDeDominio(
            "mesmo_ingrediente", f"O item já está em “{antigo.nome}”. Escolha outro ingrediente."
        )
    if not novo.ativo:
        _recusar_inativo(db, novo, status=422)
    if novo.unidade_base != antigo.unidade_base:
        raise ErroDeDominio(
            "unidade_incompativel",
            f"“{antigo.nome}” é em {antigo.unidade_base} e “{novo.nome}” é em {novo.unidade_base}. "
            "Não dá para trocar: massa não vira volume.",
        )
    movimento = Movimento(
        tipo="juncao",
        item_id=item.id,
        lote_id=None,
        quantidade_base=Decimal(0),
        motivo=f"Troca de ingrediente de “{item.nome}”: {motivo}",
        ingrediente_origem_id=antigo.id,
        ingrediente_destino_id=novo.id,
        usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
    )
    db.add(movimento)
    db.flush()
    item.ingrediente_id = novo.id
    db.add(
        TrocaIngrediente(
            item_id=item.id,
            de_ingrediente_id=antigo.id,
            para_ingrediente_id=novo.id,
            movimento_id=movimento.id,
            usuario_id=ctx.principal.usuario_id,  # type: ignore[arg-type]
            motivo=motivo,
        )
    )
    db.flush()
    return novo


def _em_uso(codigo: str, mensagem: str) -> ErroDeDominio:
    return ErroDeDominio(codigo, mensagem, status=409)


def excluir(ctx: Contexto, ingrediente_id: UUID) -> None:
    """Apaga de verdade um ingrediente cadastrado por engano. Só sem estoque, receita nem vínculo."""
    db = ctx.db
    ing = _ingrediente(db, ingrediente_id)
    item = db.scalar(select(ItemEstoque).where(ItemEstoque.ingrediente_id == ing.id).limit(1))
    if item is not None:
        raise _em_uso(
            "em_uso",
            f"Tem o item {item.nome}. Use Juntar com…",
        )
    lote = db.scalar(
        select(Lote)
        .join(ItemEstoque, ItemEstoque.id == Lote.item_id)
        .where(ItemEstoque.ingrediente_id == ing.id)
        .limit(1)
    )
    if lote is not None:
        raise _em_uso("em_uso", f"Tem o lote {lote.codigo}. Use Juntar com…")
    movimento = db.scalar(
        select(Movimento)
        .outerjoin(ItemEstoque, ItemEstoque.id == Movimento.item_id)
        .where(
            or_(
                ItemEstoque.ingrediente_id == ing.id,
                Movimento.ingrediente_origem_id == ing.id,
                Movimento.ingrediente_destino_id == ing.id,
            )
        )
        .limit(1)
    )
    if movimento is not None:
        raise _em_uso("em_uso", "Tem movimento de estoque. Use Juntar com…")
    if ing.produto_id is not None:
        produto = db.get(Produto, ing.produto_id)
        nome = produto.nome if produto else "preparo da casa"
        raise _em_uso(
            "em_uso",
            f"Está ligado ao produto {nome}. Use Juntar com…",
        )
    linha = db.execute(
        select(Produto.nome)
        .join(Receita, Receita.produto_id == Produto.id)
        .join(ReceitaLinha, ReceitaLinha.receita_id == Receita.id)
        .where(ReceitaLinha.ingrediente_id == ing.id)
        .limit(1)
    ).first()
    if linha is not None:
        raise _em_uso(
            "em_uso",
            f"Está na receita {linha[0]}. Use Juntar com…",
        )
    alvo = str(ing.id)
    for versao in db.scalars(select(ReceitaVersao)):
        for bruta in versao.linhas or []:
            if str(bruta.get("ingrediente_id") or "") != alvo:
                continue
            receita = db.get(Receita, versao.receita_id)
            produto = db.get(Produto, receita.produto_id) if receita else None
            nome = produto.nome if produto else "publicada"
            raise _em_uso(
                "em_uso",
                f"Está na receita publicada {nome}. Use Juntar com…",
            )
    inicio = datetime.now(ZoneInfo("America/Sao_Paulo")).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    sugestao = db.scalar(
        select(GigioSugestao)
        .where(
            GigioSugestao.criado_em >= inicio,
            or_(
                cast(GigioSugestao.saida, String).like(f"%{alvo}%"),
                cast(GigioSugestao.entrada, String).like(f"%{alvo}%"),
            ),
        )
        .limit(1)
    )
    if sugestao is not None:
        raise _em_uso(
            "em_uso",
            "Está numa sugestão do Gigio que ainda vale. Use Juntar com…",
        )
    padrao = db.scalar(
        select(PadraoPadaria).where(
            PadraoPadaria.ingrediente_id == ing.id,
            PadraoPadaria.ativo.is_(True),
        ).limit(1)
    )
    if padrao is not None:
        raise _em_uso(
            "em_uso",
            f"Está no padrão da casa {padrao.nome}. Use Juntar com…",
        )
    destino = db.scalar(select(Ingrediente).where(Ingrediente.juntado_em_id == ing.id).limit(1))
    if destino is not None:
        raise _em_uso(
            "em_uso",
            f"Recebeu o juntado “{destino.nome}”. Use Juntar com…",
        )
    for par in db.scalars(
        select(ParecidoDistinto).where(
            ParecidoDistinto.tipo == "ingrediente",
            or_(ParecidoDistinto.id_menor == ing.id, ParecidoDistinto.id_maior == ing.id),
        )
    ):
        db.delete(par)
    db.delete(ing)
    db.flush()


# ---------------------------------------------------------------- locais


def criar_local(ctx: Contexto, nome: str, *, padrao: bool = False) -> Local:
    db = ctx.db
    nome = " ".join(nome.split())
    nome_n = normalizar(nome)
    if not nome_n:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao local.")
    if db.scalar(select(Local).where(Local.nome_normalizado == nome_n)) is not None:
        raise ErroDeDominio("local_ja_existe", "Já existe um local com esse nome.", status=409)
    primeiro = db.scalar(select(Local).where(Local.padrao.is_(True))) is None
    local = Local(nome=nome, nome_normalizado=nome_n, padrao=False)
    db.add(local)
    db.flush()
    if padrao or primeiro:
        definir_padrao(ctx, local.id)
    return local


def definir_padrao(ctx: Contexto, local_id: UUID) -> Local:
    db = ctx.db
    local = db.scalar(select(Local).where(Local.id == local_id))
    if local is None or not local.ativo:
        raise ErroDeDominio(
            "local_inexistente", "Esse local não existe ou está inativo.", status=404
        )
    for outro in db.scalars(select(Local).where(Local.padrao.is_(True), Local.id != local.id)):
        outro.padrao = False
    db.flush()  # solta o índice único antes de marcar o novo
    local.padrao = True
    db.flush()
    return local


def editar_local(ctx: Contexto, local_id: UUID, nome: str | None, ativo: bool | None) -> Local:
    db = ctx.db
    local = db.scalar(select(Local).where(Local.id == local_id))
    if local is None:
        raise ErroDeDominio("local_inexistente", "Esse local não existe.", status=404)
    if nome is not None:
        nome = " ".join(nome.split())
        nome_n = normalizar(nome)
        if not nome_n:
            raise ErroDeDominio("nome_vazio", "Dê um nome ao local.")
        outro = db.scalar(
            select(Local).where(Local.nome_normalizado == nome_n, Local.id != local.id)
        )
        if outro is not None:
            raise ErroDeDominio("local_ja_existe", "Já existe um local com esse nome.", status=409)
        local.nome, local.nome_normalizado = nome, nome_n
    if ativo is not None and ativo != local.ativo:
        if not ativo and local.padrao:
            raise ErroDeDominio(
                "local_padrao", "Escolha outro local como padrão antes de inativar este."
            )
        local.ativo = ativo
    db.flush()
    return local
