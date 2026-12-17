"""Kit promocional: sabores da vitrine e o nome gravado da opção."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.errors import ConfirmationError
from app.models.enums import EditorialStatus
from app.models.products import Product

KIT_CHOICE_MESSAGE = "Escolha um sabor da vitrine para cada pão do kit."
NOT_A_KIT_MESSAGE = "Este item não é um kit."
KIT_ADAPTATION_MESSAGE = "O kit não aceita adaptação."
OPTION_NAME_LIMIT = 120


def is_kit(product: Product | None) -> bool:
    return product is not None and getattr(product, "kind", "bread") == "kit"


def choice_slugs(raw: dict) -> list[str]:
    """Lista de slugs. Lista vazia quando o campo não veio."""
    if "kit_choices" not in raw or raw.get("kit_choices") in (None, []):
        return []
    value = raw["kit_choices"]
    if not isinstance(value, list):
        raise ConfirmationError(KIT_CHOICE_MESSAGE)
    slugs = [str(item).strip() for item in value if str(item).strip()]
    if not slugs:
        return []
    return slugs


def eligible_flavor(session: Session, slug: str) -> Product | None:
    product = session.scalar(select(Product).where(Product.slug == slug))
    if product is None:
        return None
    if product.editorial_status != EditorialStatus.PUBLISHED.value or not product.is_available:
        return None
    if product.kind != "bread" or not product.kit_eligible:
        return None
    return product


def _has_adaptation(raw: dict) -> bool:
    adaptation = raw.get("adaptation")
    if isinstance(adaptation, dict) and str(adaptation.get("text") or "").strip():
        return True
    if str(raw.get("adaptation_text") or "").strip():
        return True
    if str(raw.get("free_ingredient_text") or "").strip():
        return True
    return False


def apply_kit_choices(
    session: Session,
    product: Product,
    variant,
    raw: dict,
    quantity: int,
) -> tuple[str | None, int | None]:
    """Devolve (nome da opção, pães físicos) só quando a linha é um kit.

    Pão comum sem kit_choices devolve (None, None) e a linha segue como está.
    """
    try:
        slugs = choice_slugs(raw)
    except ConfirmationError:
        if not is_kit(product):
            raise ConfirmationError(NOT_A_KIT_MESSAGE) from None
        raise
    if not is_kit(product):
        if slugs:
            raise ConfirmationError(NOT_A_KIT_MESSAGE)
        return None, None
    if _has_adaptation(raw):
        raise ConfirmationError(KIT_ADAPTATION_MESSAGE)
    expected = int(variant.units_per_pack or 0)
    if expected < 1 or len(slugs) != expected:
        raise ConfirmationError(KIT_CHOICE_MESSAGE)
    names: list[str] = []
    for slug in slugs:
        flavor = eligible_flavor(session, slug)
        if flavor is None:
            raise ConfirmationError(KIT_CHOICE_MESSAGE)
        names.append(flavor.name)
    label = f"{variant.display_name} · {' + '.join(names)}"
    units = expected * quantity
    return label[:OPTION_NAME_LIMIT], units


def line_payload(variant_id: str, quantity: int, choices: list | None) -> dict:
    payload = {"variant_id": str(variant_id), "quantity": quantity}
    slugs = [str(item).strip() for item in (choices or []) if str(item).strip()]
    if slugs:
        payload["kit_choices"] = slugs
    return payload
