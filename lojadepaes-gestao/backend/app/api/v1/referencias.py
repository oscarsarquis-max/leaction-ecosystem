"""Consulta da tabela de umidade. Não grava o teor no ingrediente."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import exigir
from app.domain.contexto import Contexto
from app.domain.umidade import buscar

router = APIRouter(tags=["referencias"])
Ver = Annotated[Contexto, Depends(exigir("ver_estoque"))]


@router.get("/referencias/umidade")
def get_umidade(ctx: Ver, q: Annotated[str, Query(max_length=120)] = "") -> dict:
    return {"referencias": buscar(ctx.db, q)}
