"""Chaves por cliente. Sem linha em `organizacao_funcoes`, a chave está desligada."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.errors import ErroDeDominio
from app.models.organizacao import OrganizacaoFuncao

CHAVES = ("ficha_tecnica", "precos_duplos", "menu_novo")


def _conferir(chave: str) -> str:
    nome = (chave or "").strip()
    if nome not in CHAVES:
        raise ErroDeDominio("chave_desconhecida", "Essa chave não existe.")
    return nome


def esta_ligada(db: Session, organizacao_id: UUID, chave: str) -> bool:
    nome = _conferir(chave)
    linha = db.scalar(
        select(OrganizacaoFuncao).where(
            OrganizacaoFuncao.organizacao_id == organizacao_id,
            OrganizacaoFuncao.chave == nome,
        )
    )
    return bool(linha and linha.ligada)


def ligadas(db: Session, organizacao_id: UUID) -> list[str]:
    linhas = db.scalars(
        select(OrganizacaoFuncao).where(
            OrganizacaoFuncao.organizacao_id == organizacao_id,
            OrganizacaoFuncao.ligada.is_(True),
        )
    )
    return sorted(linha.chave for linha in linhas)


def definir(db: Session, organizacao_id: UUID, chave: str, ligada: bool) -> bool:
    nome = _conferir(chave)
    linha = db.scalar(
        select(OrganizacaoFuncao).where(
            OrganizacaoFuncao.organizacao_id == organizacao_id,
            OrganizacaoFuncao.chave == nome,
        )
    )
    if linha is None:
        linha = OrganizacaoFuncao(organizacao_id=organizacao_id, chave=nome, ligada=bool(ligada))
        db.add(linha)
    else:
        linha.ligada = bool(ligada)
    linha.atualizado_em = datetime.now(timezone.utc)
    db.flush()
    return bool(linha.ligada)
