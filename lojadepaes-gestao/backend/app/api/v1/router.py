import logging
import os
from pathlib import Path

from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import AppSettings, DbSession, LojaSession
from app.api.v1 import (  # noqa: E402
    assinatura,
    auth,
    cadastros,
    custos,
    estoque,
    fichas,
    funcoes,
    gigio,
    hoje,
    hub,
    perdas,
    producao,
    produtos,
    receitas,
    referencias,
    relatorios,
    tracking,
    usuarios,
)
from app.loja_reader.demanda import verificar_contrato

api_router = APIRouter()
log = logging.getLogger("gestao.ready")


def _git_sha() -> str:
    for key in ("GIT_SHA", "SOURCE_COMMIT", "GITHUB_SHA", "COMMIT_SHA"):
        val = (os.getenv(key) or "").strip()
        if val:
            return val
    caminho = Path(__file__).resolve().parents[4] / "GIT_SHA"
    try:
        return caminho.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@api_router.get("/health", tags=["saude"])
def health() -> dict[str, str]:
    """Vivo: o processo responde. Usado pelo healthcheck do contêiner."""
    return {"status": "ok", "git_sha": _git_sha()}


@api_router.get("/ready", tags=["saude"])
def ready(
    response: Response, db: DbSession, loja: LojaSession, settings: AppSettings
) -> dict[str, object]:
    """Pronto: banco do Gestão, sessão configurada e leitura da Loja compatível."""
    estado: dict[str, object] = {
        "gestao_db": False,
        "sessao": settings.session_ready,
        "loja_leitura": False,
    }
    try:
        db.execute(text("SELECT 1"))
        estado["gestao_db"] = True
    except SQLAlchemyError:
        log.exception("banco do Gestão indisponível")
    if (settings.loja_database_url or "").strip():
        try:
            verificar_contrato(loja, fuso=settings.bakery_timezone)
            estado["loja_leitura"] = True
        except SQLAlchemyError:
            log.exception("leitura da Loja indisponível ou incompatível")
            loja.rollback()
    else:
        # Esta cópia não lê a Loja. O pronto não depende dela.
        estado["loja_leitura"] = True
    ok = all(estado.values())
    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "indisponivel", **estado}


api_router.include_router(auth.router)
api_router.include_router(assinatura.router)
api_router.include_router(hub.router)
api_router.include_router(tracking.router)
api_router.include_router(hoje.router)
api_router.include_router(estoque.router)
api_router.include_router(produtos.router)
api_router.include_router(receitas.router)
api_router.include_router(referencias.router)
api_router.include_router(producao.router)
api_router.include_router(relatorios.router)
api_router.include_router(gigio.router)
api_router.include_router(perdas.router)
api_router.include_router(custos.router)
api_router.include_router(funcoes.router)
api_router.include_router(fichas.router)
api_router.include_router(cadastros.router)
api_router.include_router(usuarios.router)
