"""Referência de umidade (TACO) e o teor de água do ingrediente.

Revision ID: 0019_umidade
Revises: 0018_plano_do_catalogo
Create Date: 2026-12-05

Só adiciona tabela e colunas. A carga vem do CSV versionado. A linha do leite
UHT é a única fora da TACO: o integral fluido está em reavaliação na fonte.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0019_umidade"
down_revision: Union[str, None] = "0018_plano_do_catalogo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CSV = Path(__file__).resolve().parents[3] / "backend" / "app" / "dados" / "taco_umidade.csv"


def upgrade() -> None:
    op.add_column("ingredientes", sa.Column("agua_pct", sa.Numeric(5, 2), nullable=True))
    op.add_column("ingredientes", sa.Column("agua_fonte", sa.String(120), nullable=True))
    op.create_check_constraint(
        "ck_ingredientes_agua_pct",
        "ingredientes",
        "agua_pct IS NULL OR (agua_pct >= 0 AND agua_pct <= 100)",
    )
    op.create_table(
        "referencia_umidade",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("numero", sa.Integer(), nullable=True),
        sa.Column("grupo", sa.String(80), nullable=False),
        sa.Column("descricao", sa.String(200), nullable=False),
        sa.Column("umidade_pct", sa.Numeric(5, 2), nullable=True),
        sa.Column("fonte", sa.String(120), nullable=False),
        sa.Column("nome_normalizado", sa.String(200), nullable=False),
        sa.CheckConstraint(
            "umidade_pct IS NULL OR (umidade_pct >= 0 AND umidade_pct <= 100)",
            name="ck_referencia_umidade_pct",
        ),
    )
    op.bulk_insert(sa.table(
        "referencia_umidade",
        sa.column("id"),
        sa.column("numero"),
        sa.column("grupo"),
        sa.column("descricao"),
        sa.column("umidade_pct"),
        sa.column("fonte"),
        sa.column("nome_normalizado"),
    ), _linhas())


def _linhas() -> list[dict]:
    from app.domain.normalizacao import normalizar

    linhas = []
    with _CSV.open(encoding="utf-8", newline="") as arquivo:
        for row in csv.DictReader(arquivo):
            bruto = (row["umidade_pct"] or "").strip()
            linhas.append(
                {
                    "id": uuid4(),
                    "numero": int(row["numero"]),
                    "grupo": row["grupo"],
                    "descricao": row["descricao"],
                    "umidade_pct": None if bruto == "" else Decimal(bruto),
                    "fonte": row["fonte"],
                    "nome_normalizado": row["nome_normalizado"],
                }
            )
    linhas.append(
        {
            "id": uuid4(),
            "numero": None,
            "grupo": "Leite e derivados",
            "descricao": "Leite de vaca integral UHT",
            "umidade_pct": Decimal("86.70"),
            "fonte": "TBCA-USP C0044G",
            "nome_normalizado": normalizar("Leite de vaca integral UHT"),
        }
    )
    return linhas


def downgrade() -> None:
    op.drop_table("referencia_umidade")
    op.drop_constraint("ck_ingredientes_agua_pct", "ingredientes", type_="check")
    op.drop_column("ingredientes", "agua_fonte")
    op.drop_column("ingredientes", "agua_pct")
