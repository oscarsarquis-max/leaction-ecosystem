"""`POST /tracking/enviar` (GESTAO-031): público, sem CSRF, com limite por IP.

As telas mandam os eventos do funil (`pageview`, `cadastro_concluir`,
`checkout_iniciar`) e o Gestão repassa ao Sponge do Hub. Responde sempre 204:
evento inválido, limite por IP e Hub fora do ar são silenciosos.
"""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import AppSettings
from app.domain import tracking

router = APIRouter(tags=["tracking"])


class EventoIn(BaseModel):
    id_sessao: str = Field(min_length=1, max_length=64)
    tipo_evento: str = Field(min_length=1, max_length=64)
    url_pagina: str = Field(default="", max_length=2048)
    dados: dict | None = None


def _ip_do_pedido(request: Request) -> str:
    """O IP de verdade: atrás do proxy, o primeiro do `X-Forwarded-For` (como o inove4us)."""
    encaminhado = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if encaminhado:
        return encaminhado[:80]
    real = (request.headers.get("X-Real-IP") or "").strip()
    if real:
        return real[:80]
    return (request.client.host if request.client else "desconhecido")[:80]


@router.post("/tracking/enviar", status_code=204)
def post_tracking_enviar(
    dados: EventoIn, request: Request, settings: AppSettings
) -> Response:
    ip = _ip_do_pedido(request)
    if tracking.dentro_do_limite(ip, settings.tracking_max_por_ip_minuto) and (
        tracking.evento_valido(dados.id_sessao, dados.tipo_evento)
    ):
        tracking.encaminhar(
            settings,
            id_sessao=dados.id_sessao,
            tipo_evento=dados.tipo_evento,
            url_pagina=dados.url_pagina,
            ip=ip,
            user_agent=request.headers.get("User-Agent") or "",
            dados=dados.dados,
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
        )
    return Response(status_code=204)
