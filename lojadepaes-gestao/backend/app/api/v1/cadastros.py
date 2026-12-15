"""Clientes, fornecedores, itens e kits."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import LojaSession, exigir
from app.core.config import Settings, get_settings
from app.domain import cadastros as cad
from app.domain.contexto import Contexto

router = APIRouter(tags=["cadastros"])

Ver = Annotated[Contexto, Depends(exigir("ver_estoque"))]
Lancar = Annotated[Contexto, Depends(exigir("lancar"))]
AppSettings = Annotated[Settings, Depends(get_settings)]


class ClienteIn(BaseModel):
    nome: str | None = None
    documento: str | None = None
    tipo: Literal["balcao", "revenda"] | None = None
    contato: str | None = None
    telefone: str | None = None
    email: str | None = None
    entrega: str | None = None
    observacao: str | None = None
    ativo: bool | None = None


class FornecedorIn(BaseModel):
    nome: str | None = None
    documento: str | None = None
    contato: str | None = None
    telefone: str | None = None
    email: str | None = None
    prazo_entrega: str | None = None
    observacao: str | None = None
    ativo: bool | None = None


class KitPecaIn(BaseModel):
    item_id: UUID
    quantidade: str = Field(min_length=1)


class KitIn(BaseModel):
    nome: str | None = None
    familia_id: UUID | None = None
    itens: list[KitPecaIn] | None = None


def _hoje(settings: Settings):
    from app.domain.estoque import hoje_em

    return hoje_em(settings.bakery_timezone)


@router.get("/clientes")
def get_clientes(ctx: Ver) -> dict:
    return cad.listar_clientes(ctx.db)


@router.post("/clientes", status_code=201)
def post_cliente(dados: ClienteIn, ctx: Lancar, loja: LojaSession) -> dict:
    return cad.criar_cliente(ctx, dados.model_dump(exclude_unset=True), loja, ctx.organizacao)


@router.get("/clientes/{cliente_id}")
def get_cliente(cliente_id: UUID, ctx: Ver, loja: LojaSession) -> dict:
    return cad.detalhe_cliente(ctx.db, cliente_id, loja, ctx.organizacao)


@router.patch("/clientes/{cliente_id}")
def patch_cliente(cliente_id: UUID, dados: ClienteIn, ctx: Lancar, loja: LojaSession) -> dict:
    return cad.editar_cliente(ctx, cliente_id, dados.model_dump(exclude_unset=True), loja, ctx.organizacao)


@router.get("/fornecedores")
def get_fornecedores(ctx: Ver) -> dict:
    return cad.listar_fornecedores(ctx.db)


@router.post("/fornecedores", status_code=201)
def post_fornecedor(dados: FornecedorIn, ctx: Lancar) -> dict:
    return cad.criar_fornecedor(ctx, dados.model_dump(exclude_unset=True))


@router.get("/fornecedores/{fornecedor_id}")
def get_fornecedor(fornecedor_id: UUID, ctx: Ver) -> dict:
    return cad.detalhe_fornecedor(ctx.db, fornecedor_id)


@router.patch("/fornecedores/{fornecedor_id}")
def patch_fornecedor(fornecedor_id: UUID, dados: FornecedorIn, ctx: Lancar) -> dict:
    return cad.editar_fornecedor(ctx, fornecedor_id, dados.model_dump(exclude_unset=True))


@router.get("/itens")
def get_itens(ctx: Ver, loja: LojaSession, settings: AppSettings) -> dict:
    return cad.listar_itens(ctx.db, ctx.organizacao, loja, _hoje(settings))


@router.get("/itens/ingrediente/{ingrediente_id}")
def get_item_ingrediente(ingrediente_id: UUID, ctx: Ver, settings: AppSettings) -> dict:
    return cad.detalhe_ingrediente_item(ctx.db, ingrediente_id, _hoje(settings))


@router.post("/kits", status_code=201)
def post_kit(dados: KitIn, ctx: Lancar, loja: LojaSession) -> dict:
    corpo = dados.model_dump(exclude_unset=True)
    if dados.itens is not None:
        corpo["itens"] = [item.model_dump() for item in dados.itens]
    return cad.criar_kit(ctx, corpo, ctx.organizacao, loja)


@router.get("/kits/{kit_id}")
def get_kit(kit_id: UUID, ctx: Ver, loja: LojaSession) -> dict:
    return cad.obter_kit(ctx.db, kit_id, ctx.organizacao, loja)


@router.patch("/kits/{kit_id}")
def patch_kit(kit_id: UUID, dados: KitIn, ctx: Lancar, loja: LojaSession) -> dict:
    corpo = dados.model_dump(exclude_unset=True)
    if dados.itens is not None:
        corpo["itens"] = [item.model_dump() for item in dados.itens]
    return cad.editar_kit(ctx, kit_id, corpo, ctx.organizacao, loja)
