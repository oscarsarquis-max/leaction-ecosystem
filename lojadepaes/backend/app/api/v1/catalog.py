from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, Response

from app.api.deps import AppSettings, DbSession, PreviewGate
from app.domain.builder_proposal import resolve_proposal
from app.domain.custom_loaf import public_builder_catalog
from app.domain.media import open_media
from app.domain.products import public_detail, public_kits, public_list, published_media
from app.domain.showcase import public_showcase
from app.domain.week_recipes import (
    featured_published,
    public_view,
    published_by_slug,
    search_published,
)
from app.schemas.catalog_public import PublicKitList, PublicProductDetail, PublicProductList

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/showcase", response_model=PublicProductList)
def catalog_showcase(db: DbSession, response: Response, _: PreviewGate) -> PublicProductList:
    response.headers["Cache-Control"] = "no-store"
    return public_showcase(db)


@router.get("/kits", response_model=PublicKitList)
def catalog_kits(db: DbSession, response: Response, _: PreviewGate) -> PublicKitList:
    response.headers["Cache-Control"] = "no-store"
    return public_kits(db)


@router.get("/products", response_model=PublicProductList)
def catalog_list(
    db: DbSession,
    response: Response,
    _: PreviewGate,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> PublicProductList:
    response.headers["Cache-Control"] = "no-store"
    return public_list(db, page, page_size)


@router.get("/products/{slug}", response_model=PublicProductDetail)
def catalog_detail(
    slug: str, db: DbSession, response: Response, _: PreviewGate
) -> PublicProductDetail:
    response.headers["Cache-Control"] = "no-store"
    return public_detail(db, slug)


@router.get("/bread-builder")
def catalog_bread_builder(db: DbSession, response: Response, _: PreviewGate) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return public_builder_catalog(db)


@router.get("/bread-builder/proposal")
def catalog_bread_builder_proposal(
    db: DbSession,
    settings: AppSettings,
    response: Response,
    _: PreviewGate,
    token: str = Query(default="", max_length=800),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return resolve_proposal(db, settings, token)


@router.get("/week-recipe")
def catalog_week_recipe(db: DbSession, response: Response, _: PreviewGate) -> dict:
    response.headers["Cache-Control"] = "no-store"
    recipe = featured_published(db)
    return {"recipe": public_view(db, recipe) if recipe is not None else None}


@router.get("/week-recipes")
def catalog_week_recipes(
    db: DbSession,
    response: Response,
    _: PreviewGate,
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=5, ge=1, le=50),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return search_published(db, q, page, page_size)


@router.get("/week-recipes/{slug}")
def catalog_week_recipe_detail(
    slug: str, db: DbSession, response: Response, _: PreviewGate
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return public_view(db, published_by_slug(db, slug))


@router.get("/media/{media_id}")
def catalog_media(
    media_id: UUID, db: DbSession, settings: AppSettings, _: PreviewGate
) -> Response:
    asset = published_media(db, media_id)
    opened = open_media(settings, asset.object_key or asset.stored_name, asset.storage_backend)
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=86400, immutable",
    }
    if hasattr(opened, "read_bytes"):
        return FileResponse(opened, media_type=asset.content_type, headers=headers)
    return Response(content=opened, media_type=asset.content_type, headers=headers)
