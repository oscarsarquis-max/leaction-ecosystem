"""Colunas e tabelas da ficha completa. Tudo opcional; nenhuma linha muda.

Revision ID: 0021_ficha_completa
Revises: 0020_funcoes
Create Date: 2026-12-15
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021_ficha_completa"
down_revision: Union[str, None] = "0020_funcoes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _colunas() -> None:
    op.add_column("ingredientes", sa.Column("densidade_g_ml", sa.Numeric(10, 4)))
    op.add_column("ingredientes", sa.Column("peso_unidade_g", sa.Numeric(12, 3)))
    op.add_column("ingredientes", sa.Column("fator_correcao", sa.Numeric(6, 4)))
    op.create_check_constraint(
        "ck_ingredientes_densidade",
        "ingredientes",
        "densidade_g_ml IS NULL OR densidade_g_ml > 0",
    )
    op.create_check_constraint(
        "ck_ingredientes_peso_unidade",
        "ingredientes",
        "peso_unidade_g IS NULL OR peso_unidade_g > 0",
    )
    op.create_check_constraint(
        "ck_ingredientes_fator",
        "ingredientes",
        "fator_correcao IS NULL OR fator_correcao >= 1",
    )

    op.add_column("receita_linhas", sa.Column("fator_correcao", sa.Numeric(6, 4)))
    op.create_check_constraint(
        "ck_receita_linhas_fator",
        "receita_linhas",
        "fator_correcao IS NULL OR fator_correcao >= 1",
    )

    op.add_column("produtos", sa.Column("custo_embalagem", sa.Numeric(12, 4)))
    op.add_column("produtos", sa.Column("custo_outros", sa.Numeric(12, 4)))
    op.add_column("produtos", sa.Column("regra_revenda_tipo", sa.String(12)))
    op.add_column("produtos", sa.Column("regra_revenda_valor", sa.Numeric(12, 4)))
    op.add_column("produtos", sa.Column("preco_revenda_manual", sa.Numeric(12, 2)))
    op.create_check_constraint(
        "ck_produtos_revenda_tipo",
        "produtos",
        "regra_revenda_tipo IS NULL OR regra_revenda_tipo IN ('margem', 'markup')",
    )
    op.drop_constraint("ck_produtos_modalidade", "produtos", type_="check")
    op.create_check_constraint(
        "ck_produtos_modalidade",
        "produtos",
        "modalidade IN ('produzido', 'comprado', 'kit')",
    )

    op.add_column("familias", sa.Column("regra_revenda_tipo", sa.String(12)))
    op.add_column("familias", sa.Column("regra_revenda_valor", sa.Numeric(12, 4)))
    op.create_check_constraint(
        "ck_familias_revenda_tipo",
        "familias",
        "regra_revenda_tipo IS NULL OR regra_revenda_tipo IN ('margem', 'markup')",
    )

    op.add_column("parametros_custo", sa.Column("regra_revenda_tipo", sa.String(12)))
    op.add_column("parametros_custo", sa.Column("regra_revenda_valor", sa.Numeric(12, 4)))
    op.create_check_constraint(
        "ck_parametros_revenda_tipo",
        "parametros_custo",
        "regra_revenda_tipo IS NULL OR regra_revenda_tipo IN ('margem', 'markup')",
    )

def _pessoa(nome: str, extra: list) -> None:
    op.create_table(
        nome,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organizacao_id", sa.Uuid(), sa.ForeignKey("organizacoes.id"), nullable=False, index=True),
        sa.Column("nome", sa.String(160), nullable=False),
        sa.Column("nome_normalizado", sa.String(160), nullable=False),
        sa.Column("documento", sa.String(14)),
        sa.Column("contato", sa.String(120)),
        sa.Column("telefone", sa.String(40)),
        sa.Column("email", sa.String(160)),
        *extra,
        sa.Column("observacao", sa.Text()),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organizacao_id", "nome_normalizado", name=f"uq_{nome}_org_nome"),
        sa.CheckConstraint(
            "documento IS NULL OR documento ~ '^[0-9]{11}$' OR documento ~ '^[0-9]{14}$'",
            name=f"ck_{nome}_documento",
        ),
    )


def upgrade() -> None:
    _colunas()
    _pessoa(
        "fornecedores",
        [sa.Column("prazo_entrega", sa.String(80))],
    )
    _pessoa(
        "clientes",
        [
            sa.Column("tipo", sa.String(12), nullable=False, server_default="balcao"),
            sa.Column("entrega", sa.Text()),
            sa.CheckConstraint("tipo IN ('balcao', 'revenda')", name="ck_clientes_tipo"),
        ],
    )
    op.create_table(
        "kit_itens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organizacao_id", sa.Uuid(), sa.ForeignKey("organizacoes.id"), nullable=False, index=True),
        sa.Column("kit_id", sa.Uuid(), sa.ForeignKey("produtos.id"), nullable=False, index=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("produtos.id"), nullable=False),
        sa.Column("quantidade", sa.Numeric(12, 3), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.UniqueConstraint("kit_id", "item_id", name="uq_kit_itens_par"),
        sa.CheckConstraint("quantidade > 0", name="ck_kit_itens_quantidade"),
        sa.CheckConstraint("kit_id <> item_id", name="ck_kit_itens_distinto"),
    )
    op.add_column("entradas", sa.Column("fornecedor_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_entradas_fornecedor", "entradas", "fornecedores", ["fornecedor_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_table("kit_itens")
    op.drop_constraint("fk_entradas_fornecedor", "entradas", type_="foreignkey")
    op.drop_column("entradas", "fornecedor_id")
    op.drop_table("clientes")
    op.drop_table("fornecedores")
    op.drop_constraint("ck_parametros_revenda_tipo", "parametros_custo", type_="check")
    op.drop_column("parametros_custo", "regra_revenda_valor")
    op.drop_column("parametros_custo", "regra_revenda_tipo")
    op.drop_constraint("ck_familias_revenda_tipo", "familias", type_="check")
    op.drop_column("familias", "regra_revenda_valor")
    op.drop_column("familias", "regra_revenda_tipo")
    op.drop_constraint("ck_produtos_modalidade", "produtos", type_="check")
    op.create_check_constraint(
        "ck_produtos_modalidade", "produtos", "modalidade IN ('produzido', 'comprado')"
    )
    op.drop_constraint("ck_produtos_revenda_tipo", "produtos", type_="check")
    op.drop_column("produtos", "preco_revenda_manual")
    op.drop_column("produtos", "regra_revenda_valor")
    op.drop_column("produtos", "regra_revenda_tipo")
    op.drop_column("produtos", "custo_outros")
    op.drop_column("produtos", "custo_embalagem")
    op.drop_constraint("ck_receita_linhas_fator", "receita_linhas", type_="check")
    op.drop_column("receita_linhas", "fator_correcao")
    op.drop_constraint("ck_ingredientes_fator", "ingredientes", type_="check")
    op.drop_constraint("ck_ingredientes_peso_unidade", "ingredientes", type_="check")
    op.drop_constraint("ck_ingredientes_densidade", "ingredientes", type_="check")
    op.drop_column("ingredientes", "fator_correcao")
    op.drop_column("ingredientes", "peso_unidade_g")
    op.drop_column("ingredientes", "densidade_g_ml")
