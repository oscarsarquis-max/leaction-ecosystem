import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.domain.errors import ErroDeDominio

CSP = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: https://lojadepaes.com.br; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def _put_padaria(request: Request) -> bool:
    return request.method.upper() == "PUT" and request.url.path.rstrip("/") == "/api/v1/padaria"


# O portal lê GET /api/v1/planos no navegador, sem cookie.
_ORIGENS_DO_PORTAL = frozenset(
    {
        "https://centraldopadeiro.com.br",
        "https://www.centraldopadeiro.com.br",
    }
)


def _cors_dos_planos(request: Request, response) -> None:
    method = request.method.upper()
    path = request.url.path.rstrip("/")
    origem = request.headers.get("origin", "")
    if origem not in _ORIGENS_DO_PORTAL:
        return
    portal = False
    if method in {"GET", "HEAD"} and path == "/api/v1/planos":
        portal = True
    elif method in {"POST", "OPTIONS"} and path == "/api/v1/tracking/central":
        portal = True
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    if not portal:
        return
    response.headers["Access-Control-Allow-Origin"] = origem
    variar = response.headers.get("vary", "")
    response.headers["Vary"] = "Origin" if not variar else f"{variar}, Origin"


def _resposta_com_mensagem(status: int, codigo: str, mensagem: str) -> JSONResponse:
    return JSONResponse(
        {"detail": {"codigo": codigo, "mensagem": mensagem}},
        status_code=status,
    )


def _spa_dir(configured: str) -> Path | None:
    candidates = [Path(configured)] if configured else []
    candidates.append(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    for path in candidates:
        if path.is_dir() and (path / "index.html").is_file():
            return path
    return None


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    application = FastAPI(
        title="Recipo",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @application.middleware("http")
    async def cabecalhos_de_seguranca(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        response.headers.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        _cors_dos_planos(request, response)
        return response

    @application.exception_handler(ErroDeDominio)
    async def regra_violada(_request: Request, exc: ErroDeDominio) -> JSONResponse:
        return JSONResponse({"detail": exc.detalhe()}, status_code=exc.status)

    @application.exception_handler(RequestValidationError)
    async def validacao_de_entrada(request: Request, exc: RequestValidationError):
        # GESTAO-033: o PUT /padaria nunca responde uma lista sem `detail.mensagem`.
        if _put_padaria(request):
            return _resposta_com_mensagem(422, "dados_invalidos", "Confira os dados informados.")
        return await request_validation_exception_handler(request, exc)

    @application.exception_handler(StarletteHTTPException)
    async def http_com_mensagem(request: Request, exc: StarletteHTTPException):
        if _put_padaria(request):
            detalhe = exc.detail
            if isinstance(detalhe, dict) and detalhe.get("mensagem"):
                return JSONResponse({"detail": detalhe}, status_code=exc.status_code)
            texto = detalhe if isinstance(detalhe, str) and detalhe else (
                "Não foi possível gravar os dados agora. Tente de novo em instantes."
            )
            codigo = {401: "nao_autenticado", 403: "recusado"}.get(exc.status_code, "erro")
            return _resposta_com_mensagem(exc.status_code, codigo, texto)
        return await http_exception_handler(request, exc)

    @application.exception_handler(Exception)
    async def erro_inesperado(request: Request, _exc: Exception) -> JSONResponse:
        logging.getLogger("gestao").exception("erro inesperado")
        if _put_padaria(request):
            return _resposta_com_mensagem(
                500,
                "erro_interno",
                "Não foi possível gravar os dados agora. Tente de novo em instantes.",
            )
        return JSONResponse({"detail": "erro interno"}, status_code=500)

    application.include_router(api_router, prefix="/api/v1")

    spa = _spa_dir(settings.spa_dir)
    if spa is not None:
        assets = spa / "assets"
        if assets.is_dir():
            application.mount("/assets", StaticFiles(directory=assets), name="spa-assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse({"detail": "não encontrado"}, status_code=404)
            candidate = (spa / full_path).resolve()
            if full_path and candidate.is_file() and spa in candidate.parents:
                return FileResponse(candidate)
            texto = (spa / "index.html").read_text(encoding="utf-8")
            url = settings.url_publica.strip().rstrip("/")
            texto = texto.replace("__GESTAO_URL_PUBLICA__", url)
            return HTMLResponse(texto, headers={"Cache-Control": "no-store"})

    return application


app = create_app()
