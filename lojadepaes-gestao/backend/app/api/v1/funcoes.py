"""Chaves ligadas da organização da sessão."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import exigir
from app.domain import funcoes
from app.domain.contexto import Contexto

router = APIRouter(tags=["funcoes"])

Ver = Annotated[Contexto, Depends(exigir("ver_estoque"))]


@router.get("/funcoes")
def get_funcoes(ctx: Ver) -> dict:
    ligadas = funcoes.ligadas(ctx.db, ctx.organizacao.id)
    return {"chaves": ligadas, "funcoes": ligadas}
