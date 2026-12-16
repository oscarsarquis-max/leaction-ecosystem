"""Resumo do dia ou do período, e as vendas lançadas no fechamento."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from app.api.deps import AppSettings, exigir
from app.domain import relatorios as rel
from app.domain.contexto import Contexto
from app.domain.estoque import hoje_em

router = APIRouter(prefix="/relatorios", tags=["relatorios"])

Ver = Annotated[Contexto, Depends(exigir("ver_estoque"))]
Lancar = Annotated[Contexto, Depends(exigir("lancar"))]
Dono = Annotated[Contexto, Depends(exigir("gerenciar_usuarios"))]


class VendaLinhaIn(BaseModel):
    produto_id: UUID
    vendido: str = Field(min_length=1)
    preco: str = Field(min_length=1)


class VendasDiaIn(BaseModel):
    data: date
    linhas: list[VendaLinhaIn] = Field(default_factory=list)


def _hoje(settings: AppSettings) -> date:
    return hoje_em(settings.bakery_timezone)


@router.get("/resumo")
def get_resumo(
    ctx: Ver,
    settings: AppSettings,
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
) -> dict:
    hoje = _hoje(settings)
    inicio, fim = rel.periodo(de, ate, hoje)
    return rel.resumo(ctx.db, ctx.organizacao, de=inicio, ate=fim, hoje=hoje, fuso=settings.bakery_timezone)


@router.get("/vendas-dia")
def get_vendas_dia(ctx: Ver, settings: AppSettings, data: Annotated[date, Query()]) -> dict:
    hoje = _hoje(settings)
    return rel.vendas_do_dia(ctx.db, ctx.organizacao, ctx.papel, data, hoje)


@router.put("/vendas-dia")
def put_vendas_dia(dados: VendasDiaIn, ctx: Lancar, settings: AppSettings) -> dict:
    hoje = _hoje(settings)
    return rel.salvar_vendas_dia(
        ctx.db,
        ctx.organizacao,
        ctx.papel,
        UUID(str(ctx.principal.usuario_id)),
        dados.data,
        hoje,
        [linha.model_dump(mode="json") for linha in dados.linhas],
    )


@router.get("/modelos")
def get_modelos(ctx: Ver) -> dict:
    return rel.listar_modelos(ctx.db, ctx.organizacao, ctx.papel)


@router.post("/modelos/previa")
def post_previa(corpo: dict, ctx: Dono, settings: AppSettings) -> dict:
    return rel.previa_modelo(ctx.db, ctx.organizacao, corpo, _hoje(settings))


@router.post("/modelos")
def post_modelo(corpo: dict, ctx: Dono) -> dict:
    return rel.criar_modelo(
        ctx.db, ctx.organizacao, ctx.papel, UUID(str(ctx.principal.usuario_id)), corpo
    )


@router.get("/modelos/{modelo_id}")
def get_modelo(modelo_id: UUID, ctx: Ver) -> dict:
    return rel.obter_modelo(ctx.db, ctx.organizacao, ctx.papel, modelo_id)


@router.put("/modelos/{modelo_id}")
def put_modelo(modelo_id: UUID, corpo: dict, ctx: Dono) -> dict:
    return rel.editar_modelo(ctx.db, ctx.organizacao, ctx.papel, modelo_id, corpo)


@router.delete("/modelos/{modelo_id}", status_code=204)
def delete_modelo(modelo_id: UUID, ctx: Dono) -> Response:
    rel.apagar_modelo(ctx.db, ctx.organizacao, ctx.papel, modelo_id)
    return Response(status_code=204)


@router.get("/modelos/{modelo_id}/dados")
def get_dados(
    modelo_id: UUID,
    ctx: Ver,
    settings: AppSettings,
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
) -> dict:
    return rel.dados_modelo(ctx.db, ctx.organizacao, ctx.papel, modelo_id, de, ate, _hoje(settings))
