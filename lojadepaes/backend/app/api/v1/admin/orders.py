import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import AdminUser, AppSettings, DbSession
from app.domain.adaptations import evaluate_adaptation
from app.domain.admin_orders import get_order_detail, list_orders

logger = logging.getLogger("lojadepaes.ops")
from app.domain.errors import ConflictError, NotFoundError
from app.domain.today_ops import set_order_time
from app.domain.orders import (
    MARK_READY_REASON,
    add_internal_note,
    confirm_delivery,
    start_production,
    transition_order,
    update_delivery_info,
)
from app.domain.storefront_orders import propose_production_date, refresh_open_checkout
from app.models.enums import OrderStatus
from app.models.orders import Order
from app.schemas.admin import (
    AdaptationEvaluateIn,
    CancelRequest,
    ConfirmDeliveryRequest,
    DeliveryInfoRequest,
    NoteCreateRequest,
    NoteOut,
    OrderDetailOut,
    OrderListOut,
    OrderListQuery,
    RescheduleRequest,
    StartProductionRequest,
    VoidDuplicateRequest,
)
from app.schemas.storefront import ProposeDateIn

router = APIRouter(prefix="/admin/orders", tags=["admin-orders"])


@router.get("", response_model=OrderListOut)
def admin_list_orders(
    db: DbSession,
    settings: AppSettings,
    principal: AdminUser,
    query: Annotated[OrderListQuery, Depends()],
) -> OrderListOut:
    del principal
    try:
        return list_orders(db, settings, query)
    except Exception:
        logger.exception("admin_orders_list_failed")
        raise


@router.get("/{order_id}", response_model=OrderDetailOut)
def admin_get_order(
    order_id: UUID, db: DbSession, settings: AppSettings, principal: AdminUser
) -> OrderDetailOut:
    del principal
    refresh_open_checkout(db, settings, order_id)
    return get_order_detail(db, order_id)


@router.post("/{order_id}/confirm", response_model=OrderDetailOut)
def admin_confirm_order(order_id: UUID, db: DbSession, principal: AdminUser) -> OrderDetailOut:
    transition_order(db, order_id, OrderStatus.CONFIRMED.value, actor_ref=principal.actor_ref)
    return get_order_detail(db, order_id)


@router.post("/{order_id}/propose-date", response_model=OrderDetailOut)
def admin_propose_date(
    order_id: UUID, payload: ProposeDateIn, db: DbSession, principal: AdminUser
) -> OrderDetailOut:
    del principal
    order = db.get(Order, order_id)
    if order is None:
        raise NotFoundError("pedido não encontrado")
    propose_production_date(db, order, payload.date)
    return get_order_detail(db, order_id)


@router.post("/{order_id}/start-production", response_model=OrderDetailOut)
def admin_start_production(
    order_id: UUID,
    db: DbSession,
    principal: AdminUser,
    payload: StartProductionRequest | None = None,
) -> OrderDetailOut:
    start_production(
        db,
        order_id,
        actor_ref=principal.actor_ref,
        unpaid_exception=bool(payload and payload.unpaid_exception),
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/confirm-delivery", response_model=OrderDetailOut)
def admin_confirm_delivery(
    order_id: UUID,
    db: DbSession,
    principal: AdminUser,
    payload: ConfirmDeliveryRequest | None = None,
) -> OrderDetailOut:
    body = payload or ConfirmDeliveryRequest()
    confirm_delivery(
        db,
        order_id,
        actor_ref=principal.actor_ref,
        align_date_to_delivery=body.align_date_to_delivery,
        align_origin=body.align_origin,
        received_by=body.received_by,
        note=body.note,
    )
    return get_order_detail(db, order_id)


class OrderTimeIn(BaseModel):
    time: str


@router.patch("/{order_id}/time", response_model=OrderDetailOut)
def admin_set_order_time(
    order_id: UUID,
    payload: OrderTimeIn,
    db: DbSession,
    principal: AdminUser,
) -> OrderDetailOut:
    try:
        set_order_time(db, order_id, payload.time, actor_ref=principal.actor_ref)
    except ConflictError:
        raise
    return get_order_detail(db, order_id)


@router.patch("/{order_id}/delivery-info", response_model=OrderDetailOut)
def admin_update_delivery_info(
    order_id: UUID,
    payload: DeliveryInfoRequest,
    db: DbSession,
    principal: AdminUser,
) -> OrderDetailOut:
    update_delivery_info(
        db,
        order_id,
        actor_ref=principal.actor_ref,
        received_by=payload.received_by,
        note=payload.note,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/reschedule", response_model=OrderDetailOut)
def admin_reschedule_order(
    order_id: UUID,
    payload: RescheduleRequest,
    db: DbSession,
    settings: AppSettings,
    principal: AdminUser,
) -> OrderDetailOut:
    from app.domain.order_reschedule import reschedule_order

    _order, notice = reschedule_order(
        db,
        settings,
        order_id,
        new_date=payload.date,
        reason=payload.reason,
        origin=payload.origin,
        actor_ref=principal.actor_ref,
        notify_customer=payload.notify_customer,
        allow_closed_day=payload.allow_closed_day,
    )
    detail = get_order_detail(db, order_id)
    if notice:
        return detail.model_copy(update={"action_notice": notice})
    return detail


@router.post("/{order_id}/void-duplicate", response_model=OrderDetailOut)
def admin_void_duplicate(
    order_id: UUID,
    payload: VoidDuplicateRequest,
    db: DbSession,
    principal: AdminUser,
) -> OrderDetailOut:
    from app.domain.void_duplicate import void_duplicate

    void_duplicate(
        db,
        order_id,
        original_order_id=payload.original_order_id,
        reason=payload.reason,
        actor_ref=principal.actor_ref,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/mark-ready", response_model=OrderDetailOut)
def admin_mark_ready(order_id: UUID, db: DbSession, principal: AdminUser) -> OrderDetailOut:
    transition_order(
        db,
        order_id,
        OrderStatus.READY.value,
        MARK_READY_REASON,
        actor_ref=principal.actor_ref,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/complete", response_model=OrderDetailOut)
def admin_complete_order(order_id: UUID, db: DbSession, principal: AdminUser) -> OrderDetailOut:
    transition_order(
        db,
        order_id,
        OrderStatus.COMPLETED.value,
        "entregue ou retirado",
        actor_ref=principal.actor_ref,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/cancel", response_model=OrderDetailOut)
def admin_cancel_order(
    order_id: UUID, payload: CancelRequest, db: DbSession, principal: AdminUser
) -> OrderDetailOut:
    transition_order(
        db,
        order_id,
        OrderStatus.CANCELLED.value,
        payload.reason,
        actor_ref=principal.actor_ref,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/items/{item_id}/adaptation", response_model=OrderDetailOut)
def admin_evaluate_adaptation(
    order_id: UUID,
    item_id: UUID,
    payload: AdaptationEvaluateIn,
    db: DbSession,
    principal: AdminUser,
) -> OrderDetailOut:
    evaluate_adaptation(
        db,
        order_id,
        item_id,
        decision=payload.decision,
        response=payload.response,
        actor_ref=principal.actor_ref,
    )
    return get_order_detail(db, order_id)


@router.post("/{order_id}/notes", response_model=NoteOut)
def admin_add_note(
    order_id: UUID, payload: NoteCreateRequest, db: DbSession, principal: AdminUser
) -> NoteOut:
    note = add_internal_note(db, order_id, payload.body, actor_ref=principal.actor_ref)
    return NoteOut(
        id=note.id, body=note.body, author_ref=note.author_ref, created_at=note.created_at
    )
