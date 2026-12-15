"""Leitura da ficha técnica. Só responde com a chave `ficha_tecnica` ligada."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import LojaSession, exigir
from app.domain import ficha
from app.domain.contexto import Contexto

router = APIRouter(tags=["fichas"])

Ver = Annotated[Contexto, Depends(exigir("ver_estoque"))]


@router.get("/fichas")
def get_fichas(ctx: Ver, loja: LojaSession) -> dict:
    return ficha.listar(ctx.db, ctx.organizacao.id, loja)


@router.get("/fichas/{produto_id}")
def get_ficha(
    produto_id: UUID,
    ctx: Ver,
    loja: LojaSession,
    pecas: str | None = None,
    massa_g: str | None = None,
) -> dict:
    return ficha.obter(ctx.db, ctx.organizacao, produto_id, loja, pecas=pecas, massa_g=massa_g)
