"""Categorias de ingrediente de cozinha (RECIPO-11). Só acrescenta; as atuais continuam.

Revision ID: 0026_categorias_cozinha
Revises: 0025_segmento
Create Date: 2026-12-22
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0026_categorias_cozinha"
down_revision: Union[str, None] = "0025_segmento"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ANTES = (
    "Farinhas",
    "Fermentos",
    "Açúcares e mel",
    "Gorduras",
    "Laticínios",
    "Ovos",
    "Sal e temperos",
    "Sementes e grãos",
    "Frutas secas e oleaginosas",
    "Chocolates e cacau",
    "Frios e embutidos",
    "Líquidos",
    "Preparos da casa",
    "Outros",
)
_NOVAS = (
    "Carnes e aves",
    "Peixes e frutos do mar",
    "Hortifrúti",
    "Massas secas",
    "Enlatados e conservas",
    "Bebidas",
)
_CATALOGO_ANTES = tuple(c for c in _ANTES if c != "Preparos da casa")


def _lista(categorias: tuple[str, ...]) -> str:
    return ",".join("'" + c + "'" for c in categorias)


def upgrade() -> None:
    op.drop_constraint("ck_ingredientes_categoria", "ingredientes", type_="check")
    op.create_check_constraint(
        "ck_ingredientes_categoria", "ingredientes", f"categoria IN ({_lista(_ANTES + _NOVAS)})"
    )
    op.drop_constraint("ck_catalogo_categoria", "catalogo_ingrediente", type_="check")
    op.create_check_constraint(
        "ck_catalogo_categoria",
        "catalogo_ingrediente",
        f"categoria IN ({_lista(_CATALOGO_ANTES + _NOVAS)})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_catalogo_categoria", "catalogo_ingrediente", type_="check")
    op.create_check_constraint(
        "ck_catalogo_categoria", "catalogo_ingrediente", f"categoria IN ({_lista(_CATALOGO_ANTES)})"
    )
    op.drop_constraint("ck_ingredientes_categoria", "ingredientes", type_="check")
    op.create_check_constraint(
        "ck_ingredientes_categoria", "ingredientes", f"categoria IN ({_lista(_ANTES)})"
    )
