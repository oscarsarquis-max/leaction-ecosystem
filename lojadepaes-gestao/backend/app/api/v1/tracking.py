"""`POST /tracking/enviar` (GESTAO-031): público, sem CSRF, com limite por IP.

As telas mandam os eventos do funil (`pageview`, `cadastro_concluir`,
`checkout_iniciar`) e o Gestão repassa ao Sponge do Hub. Responde sempre 204:
evento inválido, limite por IP e Hub fora do ar são silenciosos.
"""

import logging

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import AppSettings
from app.core.config import Settings
from app.db.session import get_engine
from app.domain import tracking
from app.domain.auth import COOKIE_SESSAO, carregar_sessao
from app.domain.contexto import OrganizacaoNaoEscolhida, SemOrganizacao, resolver_contexto

log = logging.getLogger("gestao.tracking")

router = APIRouter(tags=["tracking"])


class EventoIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id_sessao: str = Field(min_length=1, max_length=64)
    tipo_evento: str = Field(min_length=1, max_length=64)
    url_pagina: str = Field(default="", max_length=2048)
    dados: dict | None = None
    utm: dict | None = None
    referrer_url: str | None = Field(default=None, max_length=2048)
    landing_page: str | None = Field(default=None, max_length=2048)
    qa: bool | None = None


def _origem_declarada(dados: EventoIn) -> dict:
    """Campo omitido no JSON não entra. Campo presente, mesmo vazio, entra."""
    presentes = dados.model_fields_set
    payload: dict = {}
    if "utm" in presentes:
        payload["utm"] = dados.utm
    if "referrer_url" in presentes:
        payload["referrer_url"] = dados.referrer_url
    if "landing_page" in presentes:
        payload["landing_page"] = dados.landing_page
    return payload


def _ip_do_pedido(request: Request) -> str:
    """O IP de verdade: atrás do proxy, o primeiro do `X-Forwarded-For` (como o inove4us)."""
    encaminhado = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if encaminhado:
        return encaminhado[:80]
    real = (request.headers.get("X-Real-IP") or "").strip()
    if real:
        return real[:80]
    return (request.client.host if request.client else "desconhecido")[:80]


def _padaria_aberta(request: Request, settings: Settings) -> dict[str, str] | None:
    """Padaria da sessão, com a mesma resolução das rotas. Sem sessão, sem padaria."""
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        return None
    try:
        with Session(get_engine()) as db:
            carregado = carregar_sessao(db, settings, token, rotacionar_csrf=False)
            if carregado is None:
                return None
            principal, _sessao = carregado
            try:
                ctx = resolver_contexto(db, principal)
            except (SemOrganizacao, OrganizacaoNaoEscolhida):
                return None
            return {
                "instituicao_id": str(ctx.organizacao.id),
                "instituicao_nome": ctx.organizacao.nome,
                "id_usuario": str(principal.usuario_id),
            }
    except Exception:
        log.warning("tracking: sessão não lida")
        return None


@router.post("/tracking/enviar", status_code=204)
def post_tracking_enviar(
    dados: EventoIn, request: Request, settings: AppSettings
) -> Response:
    ip = _ip_do_pedido(request)
    if tracking.dentro_do_limite(ip, settings.tracking_max_por_ip_minuto) and (
        tracking.evento_valido(dados.id_sessao, dados.tipo_evento)
    ):
        padaria = _padaria_aberta(request, settings)
        tracking.encaminhar(
            settings,
            id_sessao=dados.id_sessao,
            tipo_evento=dados.tipo_evento,
            url_pagina=dados.url_pagina,
            ip=ip,
            user_agent=request.headers.get("User-Agent") or "",
            dados=dados.dados,
            instituicao_id=padaria["instituicao_id"] if padaria else None,
            instituicao_nome=padaria["instituicao_nome"] if padaria else None,
            id_usuario=padaria["id_usuario"] if padaria else None,
            origem=tracking.campos_origem(_origem_declarada(dados)),
            qa=tracking.ler_qa(dados.qa),
        )
    return Response(status_code=204)


@router.options("/tracking/central")
def options_tracking_central() -> Response:
    return Response(status_code=204)


@router.post("/tracking/central", status_code=204)
async def post_tracking_central(request: Request, settings: AppSettings) -> Response:
    """Portal Central do Padeiro. Sempre 204. O Recipes continua em /tracking/enviar."""
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    ip = _ip_do_pedido(request)
    id_sessao = str(payload.get("id_sessao") or "")
    tipo_evento = str(payload.get("tipo_evento") or "")
    if tracking.dentro_do_limite(ip, settings.tracking_max_por_ip_minuto) and (
        tracking.evento_central_valido(id_sessao, tipo_evento)
    ):
        tracking.encaminhar(
            settings,
            id_sessao=id_sessao,
            tipo_evento=tipo_evento,
            url_pagina=str(payload.get("url_pagina") or ""),
            ip=ip,
            user_agent=request.headers.get("User-Agent") or "",
            dados=tracking.dados_central(payload.get("dados")),
            sistema=tracking.SISTEMA_CENTRAL,
            origem=tracking.campos_origem(payload),
            qa=tracking.ler_qa(payload.get("qa")),
        )
    return Response(status_code=204)
