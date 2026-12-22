"""Ordens de produção: programação, demanda da Loja, escala da receita e comanda.

A quantidade impressa sai do rendimento do GESTAO-013. A foto gravada na impressão
não é recalculada numa reimpressão.
"""

from __future__ import annotations

import copy
import logging
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.errors import ErroDeDominio
from app.domain.estoque import controla_estoque
from app.domain.perdas import massa_necessaria, peso_cru_g, resolver_receita
from app.domain.receitas import (
    _fator_efetivo,
    compativel,
    folhas_publicadas,
    gramas_da_linha_publicada,
    para_base,
    peso_que_rende,
)
from app.loja_reader.demanda import LinhaVinculo, consultar_demanda_vinculo, referencias_da_comanda
from app.models.estoque import Ingrediente
from app.models.producao import Fornada, OrdemProducao, Programacao
from app.models.produtos import Produto, Receita, ReceitaLinha, ReceitaVersao

HORIZONTE_DIAS = 14
REPOSICAO_DIAS_PADRAO = 7
_GRAMA = Decimal("1")
_DECIMO = Decimal("0.1")
_MIL = Decimal(1000)
_FUNCOES = ("inoculo", "massa", "recheio", "cobertura", "finalizacao")
_ROTULO_FUNCAO = {
    "inoculo": "Inóculo",
    "massa": "Massa",
    "recheio": "Recheio",
    "cobertura": "Cobertura",
    "finalizacao": "Finalização",
}
_ROTULO_ORIGEM = {"programada": "Programada", "loja": "Loja", "avulsa": "Avulsa"}
_ROTULO_SITUACAO = {
    "planejada": "Planejada",
    "impressa": "Impressa",
    "em_producao": "Em produção",
    "concluida": "Concluída",
    "cancelada": "Cancelada",
}
SEMENTES = (
    ("Manhã 05:00", time(5, 0), 1),
    ("Tarde 13:00", time(13, 0), 2),
)
SEMENTES_RESTAURANTE = (
    ("Almoço 10:00", time(10, 0), 1),
    ("Jantar 17:00", time(17, 0), 2),
)
_TOLERANCIA_CONTA = Decimal("0.005")
_AVISO_RECEITAS = "receitas diferentes nas ordens"
log = logging.getLogger(__name__)


def texto_quantidade(gramas: Decimal) -> str:
    """Abaixo de 20 g, uma casa. De 20 g até 1 kg, gramas inteiros. A partir de 1 kg, só em kg, com 2 casas."""
    gramas = Decimal(gramas)
    if gramas >= _MIL:
        kg = (gramas / _MIL).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{kg:.2f}".replace(".", ",") + " kg"
    if gramas < 20:
        valor = gramas.quantize(_DECIMO, rounding=ROUND_HALF_UP)
        return f"{valor:.1f}".replace(".", ",") + " g"
    valor = gramas.quantize(_GRAMA, rounding=ROUND_HALF_UP)
    return f"{int(valor):,}".replace(",", ".") + " g"


def _por_unidade(produto: Produto | None, peso_final) -> bool:
    """'un' e 'Peças' só no produto com peso final por unidade.

    Componente vendido por peso, e qualquer produto sem peso final, saem pela massa.
    """
    if peso_final is None:
        return False
    if produto is not None and produto.uso_componente and produto.unidade_venda == "kg":
        return False
    return True


def texto_diferenca(valor: int) -> str:
    if valor > 0:
        return f"+{valor}"
    return f"−{abs(valor)}"


def semear_fornadas(db: Session, organizacao_id: UUID, *, sementes=None) -> None:
    existe = db.scalar(select(Fornada.id).where(Fornada.organizacao_id == organizacao_id))
    if existe is not None:
        return
    for nome, horario, ordem in (sementes or SEMENTES):
        db.add(
            Fornada(
                organizacao_id=organizacao_id,
                nome=nome,
                horario=horario,
                ordem=ordem,
                ativa=True,
            )
        )
    db.flush()


def _fornadas(db: Session, *, so_ativas: bool = False) -> list[Fornada]:
    consulta = select(Fornada).order_by(Fornada.ordem, Fornada.nome)
    if so_ativas:
        consulta = consulta.where(Fornada.ativa.is_(True))
    return list(db.scalars(consulta))


def _fornada_ou_404(db: Session, fornada_id: UUID) -> Fornada:
    fornada = db.get(Fornada, fornada_id)
    if fornada is None:
        raise ErroDeDominio("fornada_inexistente", "Esse turno não existe.", status=404)
    return fornada


def _produto_ou_404(db: Session, produto_id: UUID) -> Produto:
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo:
        raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
    return produto


def _hora(valor: time) -> str:
    return valor.strftime("%H:%M")


def _parse_hora(texto: str) -> time:
    try:
        partes = (texto or "").strip().split(":")
        valor = time(int(partes[0]), int(partes[1]))
    except (ValueError, AttributeError, IndexError):
        raise ErroDeDominio("horario_invalido", "O horário é no formato 05:00.") from None
    return valor


def fornada_dict(fornada: Fornada) -> dict:
    return {
        "id": str(fornada.id),
        "nome": fornada.nome,
        "horario": _hora(fornada.horario),
        "ordem": fornada.ordem,
        "ativa": fornada.ativa,
    }


def listar_fornadas(db: Session) -> list[dict]:
    return [fornada_dict(item) for item in _fornadas(db)]


def salvar_fornada(db: Session, organizacao_id: UUID, dados: dict, fornada_id: UUID | None = None) -> dict:
    nome = (dados.get("nome") or "").strip()
    if not nome:
        raise ErroDeDominio("nome_vazio", "Dê um nome ao turno.")
    horario = _parse_hora(dados.get("horario") or "")
    ordem = int(dados.get("ordem") or 0)
    if ordem <= 0:
        raise ErroDeDominio("ordem_invalida", "A ordem do turno começa em 1.")
    if fornada_id is None:
        fornada = Fornada(organizacao_id=organizacao_id, nome=nome, horario=horario, ordem=ordem, ativa=bool(dados.get("ativa", True)))
        db.add(fornada)
    else:
        fornada = _fornada_ou_404(db, fornada_id)
        fornada.nome = nome
        fornada.horario = horario
        fornada.ordem = ordem
        fornada.ativa = bool(dados.get("ativa", True))
    db.flush()
    return fornada_dict(fornada)


def _dias(brutos) -> list[int]:
    if not isinstance(brutos, list) or not brutos:
        raise ErroDeDominio("dias_vazios", "Escolha ao menos um dia da semana.")
    dias = []
    for item in brutos:
        try:
            dia = int(item)
        except (TypeError, ValueError):
            raise ErroDeDominio("dia_invalido", "O dia da semana não foi reconhecido.") from None
        if dia < 0 or dia > 6 or dia in dias:
            raise ErroDeDominio("dia_invalido", "O dia da semana vai de segunda a domingo, sem repetir.")
        dias.append(dia)
    return dias


def _ids_fornada(db: Session, brutos) -> list[str]:
    if not isinstance(brutos, list) or not brutos:
        raise ErroDeDominio("fornadas_vazias", "Escolha ao menos um turno.")
    ids = []
    for item in brutos:
        try:
            chave = UUID(str(item))
        except (TypeError, ValueError):
            raise ErroDeDominio("fornada_invalida", "O turno escolhido não existe.") from None
        if _fornada_ou_404(db, chave).id and str(chave) not in ids:
            ids.append(str(chave))
    return ids


def _programacao_dict(db: Session, item: Programacao) -> dict:
    produto = db.get(Produto, item.produto_id)
    return {
        "id": str(item.id),
        "produto_id": str(item.produto_id),
        "produto": produto.nome if produto else "",
        "quantidade_por_fornada": item.quantidade_por_fornada,
        "fornada_ids": [str(x) for x in item.fornada_ids or []],
        "dias_semana": [int(x) for x in item.dias_semana or []],
        "inicio": item.inicio.isoformat() if item.inicio else None,
        "fim": item.fim.isoformat() if item.fim else None,
        "ativa": item.ativa,
    }


def listar_programacoes(db: Session) -> list[dict]:
    itens = db.scalars(select(Programacao).order_by(Programacao.ativa.desc(), Programacao.id)).all()
    return [_programacao_dict(db, item) for item in itens]


def _data_ou_none(valor) -> date | None:
    if not valor:
        return None
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor))
    except ValueError:
        raise ErroDeDominio("data_invalida", "A data de vigência não foi reconhecida.") from None


def salvar_programacao(
    db: Session, organizacao_id: UUID, dados: dict, *, hoje: date, programacao_id: UUID | None = None
) -> dict:
    produto = _produto_ou_404(db, UUID(str(dados["produto_id"])))
    if produto.modalidade != "produzido":
        raise ErroDeDominio("produto_comprado", "A programação é de um produto produzido.")
    quantidade = int(dados.get("quantidade_por_fornada") or 0)
    if quantidade <= 0:
        raise ErroDeDominio("quantidade_invalida", "A quantidade por turno precisa ser maior que zero.")
    inicio = _data_ou_none(dados.get("inicio"))
    fim = _data_ou_none(dados.get("fim"))
    if inicio and fim and fim < inicio:
        raise ErroDeDominio("vigencia_invalida", "O fim da vigência é depois do início.")
    campos = dict(
        produto_id=produto.id,
        quantidade_por_fornada=quantidade,
        fornada_ids=_ids_fornada(db, dados.get("fornada_ids")),
        dias_semana=_dias(dados.get("dias_semana")),
        inicio=inicio,
        fim=fim,
        ativa=bool(dados.get("ativa", True)),
    )
    if programacao_id is None:
        item = Programacao(organizacao_id=organizacao_id, **campos)
        db.add(item)
    else:
        item = db.get(Programacao, programacao_id)
        if item is None:
            raise ErroDeDominio("programacao_inexistente", "Essa programação não existe.", status=404)
        for chave, valor in campos.items():
            setattr(item, chave, valor)
    db.flush()
    garantir_ordens(db, organizacao_id, hoje=hoje)
    return _programacao_dict(db, item)


def _desejadas(db: Session, hoje: date, ate: date) -> dict[tuple, tuple[int, UUID]]:
    ativas = {item.id for item in _fornadas(db, so_ativas=True)}
    desejadas: dict[tuple, tuple[int, UUID]] = {}
    programacoes = db.scalars(select(Programacao).where(Programacao.ativa.is_(True))).all()
    for item in programacoes:
        inicio = item.inicio or hoje
        fim = item.fim or ate
        dia = max(hoje, inicio)
        limite = min(ate, fim)
        dias = {int(d) for d in item.dias_semana or []}
        while dia <= limite:
            if dia.weekday() in dias:
                for bruto in item.fornada_ids or []:
                    fornada_id = UUID(str(bruto))
                    if fornada_id not in ativas:
                        continue
                    desejadas[(dia, fornada_id, item.produto_id)] = (item.quantidade_por_fornada, item.id)
            dia += timedelta(days=1)
    return desejadas


def garantir_ordens(db: Session, organizacao_id: UUID, *, hoje: date, ate: date | None = None) -> int:
    """Cria e atualiza ordens programadas de hoje até `ate`. Idempotente. Não mexe em impressa."""
    semear_fornadas(db, organizacao_id)
    ate = ate or (hoje + timedelta(days=HORIZONTE_DIAS))
    desejadas = _desejadas(db, hoje, ate)
    existentes = list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.origem == "programada",
                OrdemProducao.data >= hoje,
                OrdemProducao.data <= ate,
            )
        )
    )
    vistas = set()
    for ordem in existentes:
        chave = (ordem.data, ordem.fornada_id, ordem.produto_id)
        vistas.add(chave)
        if ordem.situacao != "planejada":
            continue
        if chave not in desejadas:
            db.delete(ordem)
            continue
        unidades, programacao_id = desejadas[chave]
        ordem.unidades = unidades
        ordem.programacao_id = programacao_id
    for (dia, fornada_id, produto_id), (unidades, programacao_id) in desejadas.items():
        if (dia, fornada_id, produto_id) in vistas:
            continue
        db.add(
            OrdemProducao(
                organizacao_id=organizacao_id,
                data=dia,
                fornada_id=fornada_id,
                produto_id=produto_id,
                unidades=unidades,
                origem="programada",
                programacao_id=programacao_id,
                situacao="planejada",
            )
        )
    db.flush()
    return len(desejadas)


def _versao(db: Session, receita_id: UUID) -> ReceitaVersao | None:
    return db.scalar(
        select(ReceitaVersao).where(ReceitaVersao.receita_id == receita_id).order_by(ReceitaVersao.versao.desc())
    )


def _sem_receita(db: Session, produto_id: UUID) -> bool:
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto_id))
    if receita is None:
        return True
    return _versao(db, receita.id) is None


def _texto_na_unidade(quantidade: Decimal, unidade: str) -> str | None:
    """Linha que não é em gramas aparece na comanda na unidade da receita (ml, L ou un)."""
    if unidade in ("ml", "l"):
        ml = quantidade * (Decimal(1000) if unidade == "l" else Decimal(1))
        if ml >= 1000:
            litros = (ml / Decimal(1000)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return f"{litros:.2f}".replace(".", ",") + " L"
        return f"{int(ml.quantize(Decimal(1), rounding=ROUND_HALF_UP)):,}".replace(",", ".") + " ml"
    if unidade == "un":
        valor = quantidade.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        texto = f"{valor:.1f}".replace(".", ",")
        return (texto[:-2] if texto.endswith(",0") else texto) + " un"
    return None


def _linha_folha(
    nome: str,
    quantidade: Decimal,
    *,
    funcao: str = "massa",
    componente: bool = False,
    filhos=None,
    observacao: str | None = None,
    texto: str | None = None,
) -> dict:
    return {
        "nome": nome,
        "funcao": funcao,
        "funcao_rotulo": _ROTULO_FUNCAO.get(funcao, "Massa"),
        "quantidade_g": format(quantidade, "f"),
        "texto": texto or texto_quantidade(quantidade),
        "componente": componente,
        "filhos": filhos or [],
        "observacao": observacao or None,
    }


def calcular_foto(db: Session, produto_id: UUID, unidades: int) -> dict:
    produto = db.get(Produto, produto_id)
    nome = produto.nome if produto else ""
    base = {
        "produto_id": str(produto_id),
        "produto": nome,
        "unidades": unidades,
        "sem_receita": False,
        "aviso": None,
        "peso_cru_g": None,
        "pecas": None,
        "massa_necessaria_g": None,
        "massa_receita_g": None,
        "fator": None,
        "processo_pct": None,
        "coccao_pct": None,
        "linhas": [],
        "modo_fazer": [],
        "por_unidade": True,
    }
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto_id))
    versao = _versao(db, receita.id) if receita else None
    if receita is None or versao is None:
        base["sem_receita"] = True
        base["aviso"] = "Sem receita publicada. A comanda sai sem os ingredientes."
        return base
    perdas = resolver_receita(db, receita, familia_id=produto.familia_id if produto else None, massa_total_g=None)
    proc = perdas["processo"]["percentual"]
    coc = perdas["coccao"]["percentual"]
    final = versao.peso_unidade_g if versao.peso_unidade_g is not None else receita.peso_unidade_g
    base["modo_fazer"] = list(versao.modo_fazer or [])
    base["processo_pct"] = proc
    base["coccao_pct"] = coc
    por_unidade = _por_unidade(produto, final)
    base["por_unidade"] = por_unidade
    preparadas = []
    massa_receita = Decimal(0)
    for bruta in versao.linhas or []:
        gramas = gramas_da_linha_publicada(db, bruta)
        if gramas is None:
            continue
        massa_receita += gramas
        preparadas.append((bruta, gramas))
    pecas = None
    peso_cru = None
    if por_unidade:
        if final is None or proc is None or coc is None:
            base["aviso"] = "Falta o peso final."
            return base
        final_d = Decimal(str(final))
        proc_d = Decimal(str(proc))
        coc_d = Decimal(str(coc))
        massa = massa_necessaria(unidades, final_d, coc_d, proc_d)
        cru = peso_cru_g(final_d, coc_d)
        peso_cru = int(cru)
        pecas = f"Porções de {int(cru)} g"
        if massa_receita <= 0:
            base["aviso"] = "A receita publicada não tem quantidade em gramas."
            base["massa_necessaria_g"] = int(massa)
            base["peso_cru_g"] = peso_cru
            base["pecas"] = pecas
            return base
        fator = massa / massa_receita
    else:
        if massa_receita <= 0:
            base["aviso"] = "A receita publicada não tem quantidade em gramas."
            return base
        if final is not None and proc is not None and coc is not None:
            massa = massa_necessaria(
                unidades, Decimal(str(final)), Decimal(str(coc)), Decimal(str(proc))
            )
            fator = massa / massa_receita
        else:
            massa = massa_receita * Decimal(unidades)
            fator = Decimal(unidades)
    vivas = {
        str(linha.ingrediente_id): (linha.funcao or "massa")
        for linha in db.scalars(select(ReceitaLinha).where(ReceitaLinha.receita_id == receita.id))
        if linha.ingrediente_id
    }
    linhas = []
    for bruta, gramas in preparadas:
        escalada = gramas * fator
        ing = db.get(Ingrediente, UUID(str(bruta["ingrediente_id"]))) if bruta.get("ingrediente_id") else None
        funcao = bruta.get("funcao") or (vivas.get(str(ing.id)) if ing else None) or "massa"
        if funcao not in _FUNCOES:
            funcao = "massa"
        obs = (bruta.get("observacao") or None) or None
        if isinstance(obs, str):
            obs = obs.strip() or None
        if funcao == "inoculo" and ing is not None:
            frase = f"Inóculo: {texto_quantidade(escalada)} de {ing.nome} do preparo anterior"
            linha = _linha_folha(frase, escalada, funcao=funcao, observacao=obs)
            linha["pesagem_nome"] = f"{ing.nome} · inóculo"
            linhas.append(linha)
        elif ing is not None and ing.produto_id is not None:
            filhos = [
                _linha_folha(folha["nome"], Decimal(str(folha["quantidade_g"])))
                for folha in folhas_publicadas(db, ing.produto_id, escalada)
            ]
            linhas.append(_linha_folha(ing.nome, escalada, funcao=funcao, componente=True, filhos=filhos, observacao=obs))
        else:
            unidade = str(bruta.get("unidade") or "g")
            nativo = None
            if not compativel(unidade, "g"):
                nativo = _texto_na_unidade(_decimal_de(bruta["quantidade"]) * fator, unidade)
            linhas.append(
                _linha_folha(
                    ing.nome if ing else str(bruta.get("nome") or ""),
                    escalada,
                    funcao=funcao,
                    observacao=obs,
                    texto=nativo,
                )
            )
    base.update(
        {
            "peso_cru_g": peso_cru,
            "pecas": pecas,
            "massa_necessaria_g": int(massa),
            "massa_receita_g": format(massa_receita, "f"),
            "fator": format(fator, "f"),
            "linhas": linhas,
        }
    )
    return base


def _texto_decimal(valor: Decimal | None) -> str | None:
    if valor is None:
        return None
    return format(valor, "f")


def _decimal_de(valor) -> Decimal:
    if isinstance(valor, Decimal):
        return valor
    return Decimal(str(valor))


def _funcao_da_linha(bruta: dict) -> str:
    funcao = bruta.get("funcao") or "massa"
    return funcao if funcao in _FUNCOES else "massa"


def _aviso_sem_foto(produto: str) -> str:
    return f"{produto}: sem receita ou sem peso final, fora do mínimo"


def _aviso_conversao(nome: str, unidade: str, base: str) -> str:
    return f"{nome}: falta a conversão de {unidade} para {base}"


def _somar_consumo(destino: dict[UUID, Decimal], origem: dict[UUID, Decimal]) -> None:
    for ingrediente_id, quantidade in origem.items():
        destino[ingrediente_id] = destino.get(ingrediente_id, Decimal(0)) + quantidade


def _folhas_base(
    db: Session,
    preparo_id: UUID,
    gramas: Decimal,
    visitando: set[UUID] | None = None,
) -> tuple[dict[UUID, Decimal], list[str]]:
    """Ingredientes do preparo publicado, na unidade base, na proporção de `gramas`.

    A massa em gramas é a mesma de `folhas_publicadas`. Linha que não é em gramas
    (ovo em un) entra nessa proporção, em vez de ser descartada.
    """
    visitando = set() if visitando is None else visitando
    if preparo_id in visitando or gramas <= 0:
        return {}, []
    receita = db.scalar(select(Receita).where(Receita.produto_id == preparo_id))
    if receita is None:
        return {}, []
    versao = _versao(db, receita.id)
    if versao is None or not versao.linhas:
        return {}, []
    visitando.add(preparo_id)
    massa = Decimal(0)
    for bruta in versao.linhas:
        peso_linha = gramas_da_linha_publicada(db, bruta)
        if peso_linha is not None:
            massa += peso_linha
    totais: dict[UUID, Decimal] = {}
    avisos: list[str] = []
    if massa <= 0:
        visitando.discard(preparo_id)
        return totais, avisos
    proporcao = gramas / peso_que_rende(versao, massa)
    for bruta in versao.linhas:
        _acumular_linha(db, bruta, proporcao, totais, avisos, visitando)
    visitando.discard(preparo_id)
    return totais, avisos


def _acumular_linha(
    db: Session,
    bruta: dict,
    fator: Decimal,
    totais: dict[UUID, Decimal],
    avisos: list[str],
    visitando: set[UUID],
) -> None:
    if not bruta.get("ingrediente_id") or bruta.get("quantidade") is None:
        return
    if _funcao_da_linha(bruta) == "inoculo":
        return
    ing = db.get(Ingrediente, UUID(str(bruta["ingrediente_id"])))
    if ing is None:
        return
    quantidade = _decimal_de(bruta["quantidade"])
    unidade = str(bruta.get("unidade") or "g")
    efetivo = _fator_efetivo(bruta, ing)
    if ing.produto_id is not None:
        try:
            gramas = para_base(quantidade * efetivo, unidade, "g", ing) * fator
        except ErroDeDominio:
            avisos.append(_aviso_conversao(ing.nome, unidade, "g"))
            return
        filhos, filhos_avisos = _folhas_base(db, ing.produto_id, gramas, visitando)
        _somar_consumo(totais, filhos)
        avisos.extend(filhos_avisos)
        return
    if not controla_estoque(ing):
        return
    try:
        na_base = para_base(quantidade * efetivo, unidade, ing.unidade_base, ing) * fator
    except ErroDeDominio:
        avisos.append(_aviso_conversao(ing.nome, unidade, ing.unidade_base))
        return
    totais[ing.id] = totais.get(ing.id, Decimal(0)) + na_base


def consumo_base(
    db: Session, produto_id: UUID, unidades: int
) -> tuple[dict[UUID, Decimal], list[str]]:
    """Consumo da ficha na unidade base de cada ingrediente, na escala da foto."""
    foto = calcular_foto(db, produto_id, unidades)
    if foto.get("fator") is None:
        return {}, [_aviso_sem_foto(foto.get("produto") or "produto")]
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto_id))
    versao = _versao(db, receita.id) if receita else None
    if versao is None:
        return {}, [_aviso_sem_foto(foto.get("produto") or "produto")]
    fator = Decimal(foto["fator"])
    totais: dict[UUID, Decimal] = {}
    avisos: list[str] = []
    visitando: set[UUID] = set()
    for bruta in versao.linhas or []:
        _acumular_linha(db, bruta, fator, totais, avisos, visitando)
    return totais, avisos


def _ingredientes_publicados(
    db: Session, produto_id: UUID, visitando: set[UUID] | None = None
) -> set[UUID]:
    visitando = set() if visitando is None else visitando
    if produto_id in visitando:
        return set()
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto_id))
    versao = _versao(db, receita.id) if receita else None
    if versao is None:
        return set()
    visitando.add(produto_id)
    ids: set[UUID] = set()
    for bruta in versao.linhas or []:
        if not bruta.get("ingrediente_id"):
            continue
        ingrediente_id = UUID(str(bruta["ingrediente_id"]))
        ids.add(ingrediente_id)
        ing = db.get(Ingrediente, ingrediente_id)
        if ing is not None and ing.produto_id is not None:
            ids |= _ingredientes_publicados(db, ing.produto_id, visitando)
    visitando.discard(produto_id)
    return ids


def quadro_reposicao(db: Session, hoje: date) -> dict[UUID, dict]:
    """Consumo previsto de amanhã até o prazo de cada ingrediente, numa passada.

    Abre cada combinação de produto e unidades uma vez. Soma só as datas que
    cabem no prazo daquele ingrediente.
    """
    ingredientes = list(db.scalars(select(Ingrediente)))
    prazos = {ing.id: ing.reposicao_dias or REPOSICAO_DIAS_PADRAO for ing in ingredientes}
    nomes = {ing.id: ing.nome for ing in ingredientes}
    quadro = {ing.id: {"total": Decimal(0), "avisos": []} for ing in ingredientes}
    if not prazos:
        return quadro
    maior = max(prazos.values())
    desejadas = _desejadas(db, hoje + timedelta(days=1), hoje + timedelta(days=maior))
    cache: dict[tuple, tuple[dict[UUID, Decimal], list[str]]] = {}
    uso: dict[UUID, set[UUID]] = {}
    vistos: dict[UUID, set[str]] = {ing.id: set() for ing in ingredientes}
    for (dia, _fornada_id, produto_id), (unidades, _programacao_id) in desejadas.items():
        chave = (produto_id, unidades)
        if chave not in cache:
            cache[chave] = consumo_base(db, produto_id, unidades)
        consumo, avisos = cache[chave]
        if produto_id not in uso:
            uso[produto_id] = _ingredientes_publicados(db, produto_id)
        for ingrediente_id, quantidade in consumo.items():
            prazo = prazos.get(ingrediente_id)
            if prazo is None or dia > hoje + timedelta(days=prazo):
                continue
            quadro[ingrediente_id]["total"] += quantidade
        if not avisos:
            continue
        usados = uso[produto_id]
        for ingrediente_id, prazo in prazos.items():
            if dia > hoje + timedelta(days=prazo):
                continue
            for texto in avisos:
                if texto in vistos[ingrediente_id]:
                    continue
                nome = nomes[ingrediente_id]
                toca = texto.startswith(f"{nome}: falta a conversão") or (
                    ingrediente_id in usados and texto.endswith("fora do mínimo")
                )
                if not toca:
                    continue
                vistos[ingrediente_id].add(texto)
                quadro[ingrediente_id]["avisos"].append(texto)
    return quadro


def apresentar_minimo(ing: Ingrediente, total: Decimal, saldo: Decimal, avisos: list[str]) -> dict:
    prazo = ing.reposicao_dias or REPOSICAO_DIAS_PADRAO
    calculado = total if total > 0 else None
    manual = ing.minimo_manual
    efetivo = manual if manual is not None else calculado
    diario = (total / Decimal(prazo)) if total > 0 else None
    return {
        "reposicao_dias": ing.reposicao_dias,
        "reposicao_dias_padrao": REPOSICAO_DIAS_PADRAO,
        "consumo_diario": _texto_decimal(diario),
        "minimo_calculado": _texto_decimal(calculado),
        "minimo_manual": _texto_decimal(manual),
        "minimo": _texto_decimal(efetivo),
        "abaixo_minimo": efetivo is not None and saldo < efetivo,
        "minimo_avisos": avisos,
    }


def somar_pesagem(fotos: list[dict]) -> list[dict]:
    """Soma a folha de cada ingrediente. O cabeçalho da massa-base não entra de novo."""
    totais: dict[str, Decimal] = {}
    ordem: list[str] = []
    for foto in fotos:
        if foto.get("sem_receita") or foto.get("aviso") == "Falta o peso final.":
            continue
        for linha in foto.get("linhas") or []:
            folhas = linha.get("filhos") if linha.get("componente") else [linha]
            for folha in folhas or []:
                nome = folha.get("pesagem_nome") or folha.get("nome") or ""
                if not nome:
                    continue
                if nome not in totais:
                    ordem.append(nome)
                    totais[nome] = Decimal(0)
                totais[nome] += Decimal(str(folha.get("quantidade_g") or 0))
    return [
        {"nome": nome, "quantidade_g": format(totais[nome], "f"), "texto": texto_quantidade(totais[nome])}
        for nome in ordem
    ]


def _ordem(db: Session, ordem_id: UUID) -> OrdemProducao:
    ordem = db.get(OrdemProducao, ordem_id)
    if ordem is None:
        raise ErroDeDominio("ordem_inexistente", "Essa ordem não existe.", status=404)
    return ordem


def criar_avulsa(db: Session, organizacao_id: UUID, dados: dict) -> dict:
    semear_fornadas(db, organizacao_id)
    produto = _produto_ou_404(db, UUID(str(dados["produto_id"])))
    fornada = _fornada_ou_404(db, UUID(str(dados["fornada_id"])))
    unidades = int(dados.get("unidades") or 0)
    if unidades <= 0:
        raise ErroDeDominio("quantidade_invalida", "As unidades precisam ser maiores que zero.")
    dia = _data_ou_none(dados.get("data"))
    if dia is None:
        raise ErroDeDominio("data_invalida", "Informe o dia da ordem.")
    existe = db.scalar(
        select(OrdemProducao.id).where(
            OrdemProducao.data == dia,
            OrdemProducao.fornada_id == fornada.id,
            OrdemProducao.produto_id == produto.id,
            OrdemProducao.origem == "avulsa",
        )
    )
    if existe is not None:
        raise ErroDeDominio("ordem_existente", "Já existe uma ordem avulsa deste produto neste turno.")
    ordem = OrdemProducao(
        organizacao_id=organizacao_id,
        data=dia,
        fornada_id=fornada.id,
        produto_id=produto.id,
        unidades=unidades,
        origem="avulsa",
        situacao="planejada",
        observacao=(dados.get("observacao") or "").strip() or None,
    )
    db.add(ordem)
    db.flush()
    return _ordem_dict(db, ordem)


def alterar_ordem(db: Session, ordem_id: UUID, dados: dict) -> dict:
    ordem = _ordem(db, ordem_id)
    if ordem.situacao == "concluida":
        raise ErroDeDominio("ordem_concluida", "Ordem concluída não pode ser editada.")
    if ordem.situacao != "planejada":
        raise ErroDeDominio("ordem_impressa", "Esta ordem já foi impressa. A comanda guardou as quantidades.")
    if "unidades" in dados and dados["unidades"] is not None:
        unidades = int(dados["unidades"])
        if unidades <= 0:
            raise ErroDeDominio("quantidade_invalida", "As unidades precisam ser maiores que zero.")
        ordem.unidades = unidades
    if dados.get("fornada_id"):
        ordem.fornada_id = _fornada_ou_404(db, UUID(str(dados["fornada_id"]))).id
    if "observacao" in dados:
        ordem.observacao = (dados.get("observacao") or "").strip() or None
    db.flush()
    return _ordem_dict(db, ordem)


def cancelar_ordem(db: Session, ordem_id: UUID) -> dict:
    ordem = _ordem(db, ordem_id)
    if ordem.situacao == "concluida":
        raise ErroDeDominio("ordem_concluida", "Ordem concluída não pode ser cancelada.")
    if ordem.situacao == "cancelada":
        return _ordem_dict(db, ordem)
    ordem.situacao = "cancelada"
    db.flush()
    return _ordem_dict(db, ordem)


def _ordem_dict(db: Session, ordem: OrdemProducao) -> dict:
    produto = db.get(Produto, ordem.produto_id)
    foto = ordem.foto if ordem.situacao != "planejada" and ordem.foto else None
    conta = foto or calcular_foto(db, ordem.produto_id, ordem.unidades)
    diferenca = ordem.demanda_diferenca
    return {
        "id": str(ordem.id),
        "data": ordem.data.isoformat(),
        "fornada_id": str(ordem.fornada_id),
        "produto_id": str(ordem.produto_id),
        "produto": produto.nome if produto else conta.get("produto") or "",
        "unidades": ordem.unidades,
        "origem": ordem.origem,
        "origem_rotulo": _ROTULO_ORIGEM.get(ordem.origem, ordem.origem),
        "situacao": ordem.situacao,
        "situacao_rotulo": _ROTULO_SITUACAO.get(ordem.situacao, ordem.situacao),
        "pecas": conta.get("pecas"),
        "massa_necessaria_g": conta.get("massa_necessaria_g"),
        "massa": texto_quantidade(Decimal(conta["massa_necessaria_g"])) if conta.get("massa_necessaria_g") else None,
        "sem_receita": bool(conta.get("sem_receita")),
        "aviso": conta.get("aviso"),
        "demanda_diferenca": diferenca,
        "diferenca_texto": texto_diferenca(diferenca) if diferenca else None,
        "observacao": ordem.observacao,
        "via": ordem.via,
        "comanda_numero": ordem.comanda_numero,
        "unidades_produzidas": ordem.unidades_produzidas,
        "concluida_em": ordem.concluida_em.isoformat() if ordem.concluida_em else None,
    }


def concluir_ordens(db: Session, itens: list[dict], *, hoje: date, usuario_id: UUID) -> dict:
    """Grava o que saiu do forno. Não cria movimento e não altera lote.

    Uma transação só: quem chama dá commit; qualquer erro desfaz o lote inteiro.
    """
    if not itens or len(itens) > 50:
        raise ErroDeDominio("lote_invalido", "Conclua de 1 a 50 ordens de cada vez.")
    gravadas = []
    for item in itens:
        ordem = _ordem(db, UUID(str(item["id"])))
        if ordem.situacao == "cancelada":
            raise ErroDeDominio("ordem_cancelada", "Ordem cancelada não pode ser concluída.")
        if ordem.situacao not in ("planejada", "impressa", "concluida"):
            raise ErroDeDominio(
                "ordem_nao_concluivel",
                "Só dá para concluir uma ordem planejada, impressa ou já concluída.",
            )
        if ordem.data > hoje:
            raise ErroDeDominio(
                "ordem_futura",
                "Só dá para concluir ordens de hoje ou de dias anteriores.",
            )
        produzidas = int(item["unidades_produzidas"])
        if produzidas < 0:
            raise ErroDeDominio("quantidade_invalida", "As unidades que saíram não podem ser negativas.")
        ordem.situacao = "concluida"
        ordem.unidades_produzidas = produzidas
        ordem.concluida_em = datetime.now(UTC)
        ordem.concluida_por = usuario_id
        texto = (item.get("observacao") or "").strip()
        if texto:
            if len(texto) > 200:
                raise ErroDeDominio("observacao_longa", "O motivo tem no máximo 200 letras.")
            ordem.observacao = f"{ordem.observacao} · {texto}" if ordem.observacao else texto
        gravadas.append(ordem)
    db.flush()
    return {"ordens": [_ordem_dict(db, ordem) for ordem in gravadas]}


def calendario(db: Session, organizacao_id: UUID, *, hoje: date, de: date, ate: date) -> dict:
    garantir_ordens(db, organizacao_id, hoje=hoje)
    ordens = list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.data >= de,
                OrdemProducao.data <= ate,
                OrdemProducao.situacao != "cancelada",
            )
        )
    )
    return {
        "hoje": hoje.isoformat(),
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "fornadas": listar_fornadas(db),
        "ordens": [_ordem_dict(db, ordem) for ordem in ordens],
    }


def _produto_da_loja(db: Session, product_id: str | None, variant_id: str | None) -> Produto | None:
    if variant_id:
        achado = db.scalar(
            select(Produto).where(Produto.origem_loja_id == UUID(variant_id), Produto.ativo.is_(True))
        )
        if achado is not None:
            return achado
    if product_id:
        return db.scalar(
            select(Produto).where(Produto.origem_loja_id == UUID(product_id), Produto.ativo.is_(True))
        )
    return None


def _nome_loja(linha: LinhaVinculo) -> str:
    nome = linha.produto_ou_massa or "Item sem nome"
    if linha.variante_ou_forma:
        return f"{nome} · {linha.variante_ou_forma}"
    return nome


def trazer_loja(
    db: Session,
    loja: Session,
    organizacao_id: UUID,
    *,
    de: date,
    ate: date,
    fuso: str,
) -> dict:
    semear_fornadas(db, organizacao_id)
    ativas = _fornadas(db, so_ativas=True)
    if not ativas:
        raise ErroDeDominio("sem_fornada", "Cadastre um turno ativo antes de trazer os pedidos.")
    primeira = ativas[0]
    linhas = consultar_demanda_vinculo(loja, de=de, ate=ate, fuso=fuso)
    demandas: dict[tuple[date, UUID], dict] = {}
    sem_vinculo = []
    for linha in linhas:
        if linha.paes_fisicos <= 0:
            continue
        produto = _produto_da_loja(db, linha.product_id, linha.product_variant_id)
        if produto is None:
            sem_vinculo.append(
                {
                    "data": linha.fornada_data.isoformat(),
                    "nome": _nome_loja(linha),
                    "unidades": linha.paes_fisicos,
                    "pedidos": linha.pedido_ids,
                }
            )
            continue
        chave = (linha.fornada_data, produto.id)
        atual = demandas.setdefault(
            chave, {"unidades": 0, "pedidos": [], "produto_id": produto.id}
        )
        atual["unidades"] += linha.paes_fisicos
        for pedido in linha.pedido_ids:
            if pedido not in atual["pedidos"]:
                atual["pedidos"].append(pedido)
    existentes = list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.origem == "loja",
                OrdemProducao.data >= de,
                OrdemProducao.data <= ate,
            )
        )
    )
    por_chave = {(ordem.data, ordem.produto_id): ordem for ordem in existentes}
    for chave, demanda in demandas.items():
        ordem = por_chave.get(chave)
        if ordem is None:
            db.add(
                OrdemProducao(
                    organizacao_id=organizacao_id,
                    data=chave[0],
                    fornada_id=primeira.id,
                    produto_id=demanda["produto_id"],
                    unidades=demanda["unidades"],
                    origem="loja",
                    situacao="planejada",
                    loja_pedido_ids=demanda["pedidos"],
                )
            )
            continue
        if ordem.situacao == "planejada":
            ordem.unidades = demanda["unidades"]
            ordem.loja_pedido_ids = demanda["pedidos"]
            ordem.demanda_diferenca = None
        elif ordem.situacao not in ("cancelada", "concluida"):
            diferenca = demanda["unidades"] - ordem.unidades
            ordem.demanda_diferenca = diferenca or None
            ordem.loja_pedido_ids = demanda["pedidos"]
    for chave, ordem in por_chave.items():
        if chave in demandas or ordem.situacao in ("cancelada", "concluida"):
            continue
        if ordem.situacao == "planejada":
            db.delete(ordem)
        else:
            ordem.demanda_diferenca = -ordem.unidades
    db.flush()
    return {"sem_vinculo": sem_vinculo, "fornada_id": str(primeira.id)}


def _partes_origem(ordens: list[OrdemProducao]) -> list[str]:
    totais: dict[str, int] = {}
    for ordem in ordens:
        totais[ordem.origem] = totais.get(ordem.origem, 0) + ordem.unidades
    partes = []
    for origem in ("programada", "loja", "avulsa"):
        n = totais.pop(origem, None)
        if not n:
            continue
        if origem == "programada":
            partes.append("1 programada" if n == 1 else f"{n} programadas")
        elif origem == "loja":
            partes.append(f"{n} da Loja")
        else:
            partes.append("1 avulsa" if n == 1 else f"{n} avulsas")
    for origem, n in totais.items():
        partes.append(f"{n} {origem}")
    return partes


def _grupos_produto(ordens: list[OrdemProducao]) -> list[list[OrdemProducao]]:
    grupos: dict[UUID, list[OrdemProducao]] = {}
    for ordem in ordens:
        grupos.setdefault(ordem.produto_id, []).append(ordem)
    return list(grupos.values())


def _somar_linhas(listas: list[list[dict]]) -> list[dict]:
    ordem_chaves: list[tuple] = []
    acc: dict[tuple, dict] = {}
    for linhas in listas:
        for linha in linhas:
            chave = (linha.get("funcao"), linha.get("nome"))
            if chave not in acc:
                copia = {
                    "nome": linha.get("nome"),
                    "funcao": linha.get("funcao") or "massa",
                    "funcao_rotulo": linha.get("funcao_rotulo") or "Massa",
                    "quantidade_g": "0",
                    "texto": "",
                    "componente": bool(linha.get("componente")),
                    "filhos": [],
                    "observacao": linha.get("observacao"),
                }
                if linha.get("pesagem_nome"):
                    copia["pesagem_nome"] = linha["pesagem_nome"]
                acc[chave] = copia
                ordem_chaves.append(chave)
            atual = acc[chave]
            qtd = Decimal(str(atual["quantidade_g"])) + Decimal(str(linha.get("quantidade_g") or 0))
            atual["quantidade_g"] = format(qtd, "f")
            atual["texto"] = texto_quantidade(qtd)
            if linha.get("filhos"):
                atual["filhos"] = _somar_linhas([atual["filhos"], linha["filhos"]])
    return [acc[chave] for chave in ordem_chaves]


def _gramas_das_linhas(linhas: list[dict] | None) -> Decimal:
    """Soma o que entra na massa. A massa-base expandida entra uma vez, pelos filhos."""
    total = Decimal(0)
    for linha in linhas or []:
        if linha.get("componente"):
            total += _gramas_das_linhas(linha.get("filhos"))
        else:
            total += Decimal(str(linha.get("quantidade_g") or 0))
    return total


def aviso_conta(foto: dict) -> str | None:
    """A soma dos ingredientes tem de ser a massa. Tolerância de 0,5% pelo arredondamento."""
    if not foto or foto.get("sem_receita") or foto.get("aviso"):
        return None
    if not foto.get("massa_necessaria_g") or not foto.get("linhas"):
        return None
    massa = Decimal(str(foto["massa_necessaria_g"]))
    if massa <= 0:
        return None
    soma = _gramas_das_linhas(foto.get("linhas"))
    if abs(soma - massa) / massa <= _TOLERANCIA_CONTA:
        return None
    return (
        f"Conta não fecha: ingredientes {texto_quantidade(soma)} × massa {texto_quantidade(massa)}. "
        "Revise a receita"
    )


def _marcar_conta(foto: dict) -> dict:
    aviso = aviso_conta(foto)
    if not aviso:
        return foto
    log.warning("%s", aviso)
    foto["aviso"] = aviso
    return foto


def _chave_linha(linha: dict) -> str:
    if linha.get("pesagem_nome"):
        return str(linha["pesagem_nome"])
    nome = str(linha.get("nome") or "")
    if nome.startswith("Inóculo:") and " de " in nome and nome.endswith("do preparo anterior"):
        miolo = nome.split(" de ", 1)[1].removesuffix(" do preparo anterior")
        return f"{miolo} · inóculo"
    return nome


def _assinatura_receita(foto: dict) -> tuple:
    unidades = Decimal(str(foto.get("unidades") or 0))
    folhas: list[tuple[str, str]] = []

    def andar(linhas: list[dict] | None) -> None:
        for linha in linhas or []:
            if linha.get("componente"):
                andar(linha.get("filhos"))
                continue
            qtd = Decimal(str(linha.get("quantidade_g") or 0))
            por = (qtd / unidades) if unidades else qtd
            folhas.append((_chave_linha(linha), format(por.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), "f")))

    andar(foto.get("linhas"))
    return (
        str(foto.get("processo_pct")),
        str(foto.get("coccao_pct")),
        str(foto.get("peso_cru_g")),
        tuple(sorted(folhas)),
    )


def _foto_do_grupo(db: Session, grupo: list[OrdemProducao]) -> dict:
    """Uma foto para a soma. Reimpressão usa a foto gravada e não recalcula a receita."""
    unidades = sum(ordem.unidades for ordem in grupo)
    if all(not ordem.foto for ordem in grupo):
        return _marcar_conta(calcular_foto(db, grupo[0].produto_id, unidades))
    fotos = []
    for ordem in grupo:
        if ordem.foto:
            fotos.append(copy.deepcopy(ordem.foto))
        else:
            fotos.append(calcular_foto(db, ordem.produto_id, ordem.unidades))
    if len(fotos) > 1 and len({_assinatura_receita(foto) for foto in fotos}) > 1:
        base = copy.deepcopy(fotos[0])
        base["unidades"] = unidades
        base["linhas"] = []
        base["massa_necessaria_g"] = None
        base["pecas"] = None
        base["aviso"] = _AVISO_RECEITAS
        log.warning("%s", _AVISO_RECEITAS)
        return base
    base = copy.deepcopy(fotos[0])
    massas = [Decimal(str(foto["massa_necessaria_g"])) for foto in fotos if foto.get("massa_necessaria_g")]
    base["unidades"] = unidades
    base["massa_necessaria_g"] = int(sum(massas)) if massas else None
    base["linhas"] = _somar_linhas([foto.get("linhas") or [] for foto in fotos])
    aviso_antigo = next((foto.get("aviso") for foto in fotos if foto.get("aviso")), None)
    base["aviso"] = aviso_antigo
    if aviso_antigo:
        return base
    return _marcar_conta(base)


def _referencias_do_grupo(db: Session, loja: Session | None, grupo: list[OrdemProducao]) -> list[dict]:
    if loja is None:
        return []
    ids: list[str] = []
    for ordem in grupo:
        if ordem.origem != "loja":
            continue
        for pedido in ordem.loja_pedido_ids or []:
            texto = str(pedido)
            if texto not in ids:
                ids.append(texto)
    if not ids:
        return []
    produto = db.get(Produto, grupo[0].produto_id)
    origem = produto.origem_loja_id if produto is not None else None
    if origem is None:
        return []
    return referencias_da_comanda(loja, pedido_ids=ids, origem_loja_id=str(origem))


def _folha_do_grupo(
    db: Session, grupo: list[OrdemProducao], *, loja: Session | None, por: str, fuso: str, numero: int | None
) -> dict:
    foto = _foto_do_grupo(db, grupo)
    unidades = sum(ordem.unidades for ordem in grupo)
    partes = _partes_origem(grupo)
    quando = None
    impressa = next((ordem for ordem in grupo if ordem.impressa_em is not None), None)
    if impressa is not None and impressa.impressa_em is not None:
        quando = impressa.impressa_em.astimezone(ZoneInfo(fuso)).strftime("%d/%m/%Y %H:%M")
    via = min(ordem.via or 0 for ordem in grupo)
    por_unidade = foto.get("por_unidade")
    if por_unidade is None:
        por_unidade = True
    observacoes = [ordem.observacao for ordem in grupo if ordem.observacao]
    return {
        "ordem_id": str(grupo[0].id),
        "produto": foto.get("produto") or "",
        "unidades": unidades,
        "origens": " + ".join(partes) if len(partes) > 1 else None,
        "loja": _referencias_do_grupo(db, loja, grupo),
        "por_unidade": bool(por_unidade),
        "pecas": foto.get("pecas") if por_unidade else None,
        "massa": texto_quantidade(Decimal(foto["massa_necessaria_g"])) if foto.get("massa_necessaria_g") else None,
        "sem_receita": bool(foto.get("sem_receita")),
        "aviso": foto.get("aviso"),
        "linhas": foto.get("linhas") or [],
        "modo_fazer": foto.get("modo_fazer") or [],
        "observacao": " · ".join(observacoes) or None,
        "situacao": grupo[0].situacao,
        "via": via,
        "via_rotulo": f"{via}ª via" if via > 1 else None,
        "comanda_numero": next((ordem.comanda_numero for ordem in grupo if ordem.comanda_numero), None) or numero,
        "impressa_em": quando,
        "impressa_por": (impressa.impressa_por if impressa is not None else None) or (por if via else None),
    }


def _ordens_da_fornada(db: Session, dia: date, fornada_id: UUID) -> list[OrdemProducao]:
    return list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.data == dia,
                OrdemProducao.fornada_id == fornada_id,
                OrdemProducao.situacao != "cancelada",
            )
        )
    )


def montar_comanda(
    db: Session, *, dia: date, fornada_id: UUID, por: str, fuso: str, loja: Session | None = None
) -> dict:
    fornada = _fornada_ou_404(db, fornada_id)
    ordens = _ordens_da_fornada(db, dia, fornada_id)
    if not ordens:
        raise ErroDeDominio("comanda_vazia", "Não há ordem neste turno.")
    numero = next((ordem.comanda_numero for ordem in ordens if ordem.comanda_numero), None)
    blocos = [
        _folha_do_grupo(db, grupo, loja=loja, por=por, fuso=fuso, numero=numero)
        for grupo in _grupos_produto(ordens)
    ]
    vias = [bloco["via"] for bloco in blocos]
    via = min(vias) if vias else 0
    return {
        "data": dia.isoformat(),
        "fornada": fornada_dict(fornada),
        "numero": numero,
        "via": via,
        "via_rotulo": f"{via}ª via" if via > 1 else None,
        "impressa_em": next((bloco["impressa_em"] for bloco in blocos if bloco["impressa_em"]), None),
        "impressa_por": next((bloco["impressa_por"] for bloco in blocos if bloco["impressa_por"]), None),
        "produtos": blocos,
        "pesagem": somar_pesagem(
            [
                {"linhas": bloco["linhas"], "sem_receita": bloco["sem_receita"], "aviso": bloco["aviso"]}
                for bloco in blocos
            ]
        ),
    }


def imprimir_comanda(
    db: Session,
    organizacao_id: UUID,
    *,
    dia: date,
    fornada_id: UUID,
    por: str,
    fuso: str,
    loja: Session | None = None,
) -> dict:
    _fornada_ou_404(db, fornada_id)
    ordens = _ordens_da_fornada(db, dia, fornada_id)
    if not ordens:
        raise ErroDeDominio("comanda_vazia", "Não há ordem neste turno.")
    agora = datetime.now(UTC)
    novas = [ordem for ordem in ordens if not ordem.via]
    numero = next((ordem.comanda_numero for ordem in ordens if ordem.comanda_numero), None)
    if novas and numero is None:
        ultimo = db.scalar(select(func.max(OrdemProducao.comanda_numero))) or 0
        numero = int(ultimo) + 1
    for ordem in ordens:
        if not ordem.via:
            ordem.via = 1
            ordem.situacao = "impressa"
            ordem.impressa_em = agora
            ordem.impressa_por = por
            ordem.comanda_numero = numero
        else:
            ordem.via += 1
    folha = montar_comanda(db, dia=dia, fornada_id=fornada_id, por=por, fuso=fuso, loja=loja)
    for ordem in ordens:
        if ordem.foto is None:
            ordem.foto = calcular_foto(db, ordem.produto_id, ordem.unidades)
    db.flush()
    return folha


def resumo_hoje(db: Session, hoje: date) -> list[dict]:
    ordens = list(
        db.scalars(
            select(OrdemProducao).where(OrdemProducao.data == hoje, OrdemProducao.situacao != "cancelada")
        )
    )
    saida = []
    for fornada in _fornadas(db, so_ativas=True):
        delas = [ordem for ordem in ordens if ordem.fornada_id == fornada.id]
        saida.append(
            {
                "fornada_id": str(fornada.id),
                "fornada": fornada.nome,
                "horario": _hora(fornada.horario),
                "unidades": sum(ordem.unidades for ordem in delas),
                "ordens": len(delas),
                "pedido_mudou": any(ordem.demanda_diferenca for ordem in delas),
            }
        )
    return saida


def etapa_producao(db: Session, hoje: date):
    from app.domain.estoque import ATENCAO, EM_DIA, FALTA, Etapa

    ordens = list(
        db.scalars(
            select(OrdemProducao).where(OrdemProducao.data == hoje, OrdemProducao.situacao != "cancelada")
        )
    )
    if not ordens:
        return Etapa("producao", "Produção", "O que faço hoje?", FALTA, "nada planejado hoje", "/producao")
    if any(ordem.demanda_diferenca for ordem in ordens):
        return Etapa("producao", "Produção", "O que faço hoje?", ATENCAO, "pedido mudou", "/producao")
    if any(_sem_receita(db, ordem.produto_id) for ordem in ordens):
        return Etapa("producao", "Produção", "O que faço hoje?", ATENCAO, "sem receita", "/producao")
    return Etapa(
        "producao",
        "Produção",
        "O que faço hoje?",
        EM_DIA,
        f"{len(ordens)} {'ordem' if len(ordens) == 1 else 'ordens'}",
        "/producao",
    )
