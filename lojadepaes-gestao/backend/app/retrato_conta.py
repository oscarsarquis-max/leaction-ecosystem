"""Retrato diário da padaria para o Sponge. Só leitura no banco da Gestão.

Cada padaria vira um `conta_snapshot` com plano e contagens. Receita, custo,
preço e ingrediente não saem daqui. O nome da pessoa e o e-mail também não.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.escopo import ativar_escopo
from app.db.session import get_engine
from app.domain.assinatura import limites_do_plano, plano_efetivo, uso_receitas, uso_usuarios
from app.domain.tracking import SISTEMA_ORIGEM, encaminhar
from app.models.organizacao import Membro, Organizacao
from app.models.usuarios import Sessao

log = logging.getLogger("gestao.retrato")

FUSO = ZoneInfo("America/Sao_Paulo")
USUARIO_REF = "sistema:snapshot"
CAMPOS = (
    "data_ref",
    "plano",
    "plano_pago",
    "receitas_ativas",
    "limite_receitas",
    "usuarios",
    "limite_usuarios",
    "ultimo_acesso",
)


def data_ref_hoje() -> str:
    return datetime.now(FUSO).date().isoformat()


def sessao_retrato(organizacao_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"snapshot:recipes:{organizacao_id}"))


def _ultimo_acesso(db: Session, organizacao_id) -> str | None:
    quando = db.scalar(
        select(func.max(Sessao.ultimo_uso_em))
        .join(Membro, Membro.usuario_id == Sessao.usuario_id)
        .where(Membro.organizacao_id == organizacao_id, Membro.ativo.is_(True))
    )
    if quando is None:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=FUSO)
    return quando.astimezone(FUSO).date().isoformat()


def montar_retrato(db: Session, org: Organizacao, *, quando: datetime | None = None) -> dict:
    """Contagens da padaria aberta neste escopo. Não inclui o conteúdo da receita."""
    ativar_escopo(db, org.id)
    plano = plano_efetivo(org, quando=quando)
    limites = limites_do_plano(plano)
    dados = {
        "data_ref": data_ref_hoje(),
        "plano": plano,
        "plano_pago": plano != "gratuito",
        "receitas_ativas": uso_receitas(db),
        "limite_receitas": limites.get("receitas"),
        "usuarios": uso_usuarios(db, org.id),
        "limite_usuarios": limites.get("usuarios"),
        "ultimo_acesso": _ultimo_acesso(db, org.id),
    }
    return {campo: dados[campo] for campo in CAMPOS}


def coletar(db: Session) -> list[dict]:
    orgs = db.scalars(
        select(Organizacao).where(Organizacao.ativo.is_(True)).order_by(Organizacao.nome_curto)
    ).all()
    return [
        {"id": str(org.id), "nome": org.nome, "dados": montar_retrato(db, org)}
        for org in orgs
    ]


def enviar(item: dict) -> bool:
    settings = get_settings()
    return encaminhar(
        settings,
        id_sessao=sessao_retrato(item["id"]),
        tipo_evento="conta_snapshot",
        url_pagina="/sistema/snapshot",
        ip="127.0.0.1",
        user_agent="recipes-retrato/1",
        dados=item["dados"],
        sistema=SISTEMA_ORIGEM,
        instituicao_id=item["id"],
        instituicao_nome=item["nome"],
        id_usuario=USUARIO_REF,
    )


def main() -> int:
    with Session(get_engine()) as db:
        try:
            itens = coletar(db)
        finally:
            db.rollback()
    enviados = 0
    falhas = 0
    for item in itens:
        if enviar(item):
            enviados += 1
        else:
            falhas += 1
            log.error("retrato não aceito para %s", item["id"])
    log.info("retrato recipes: %s padarias, %s falhas", enviados, falhas)
    print(f"padarias={enviados} falhas={falhas}")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
