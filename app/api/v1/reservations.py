"""Reservation REST endpoints with auth, ownership checks, and scoped idempotency."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.dependencies import (
    get_audit_service,
    get_language,
    get_order_service,
    get_reservation_service,
    require_permission,
)
from app.core.exceptions import PermissionDenied
from app.i18n.translator import translator
from app.models.user import User
from app.monitoring.metrics import AUTHZ_DENIALS_TOTAL
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.reservation import ReservationCreate, ReservationResponse
from app.security.permissions import Permission, is_privileged_role
from app.services.audit_service import AuditService
from app.services.order_service import OrderService
from app.services.reservation_service import ReservationService

router = APIRouter(prefix="/reservations", tags=["Reservations"])


def _assert_reservation_owner(
    *,
    owner_user_id: uuid.UUID | None,
    actor: User,
    audit: AuditService,
    action: str,
    reservation_id: uuid.UUID,
) -> None:
    if is_privileged_role(actor.role):
        return
    if owner_user_id != actor.id:
        AUTHZ_DENIALS_TOTAL.labels(resource_type="reservation").inc()
        audit.record(
            action=action,
            resource_type="reservation",
            resource_id=str(reservation_id),
            outcome="denied",
            actor_id=actor.id,
            actor_role=actor.role,
        )
        raise PermissionDenied(details={"resource": "reservation"})


@router.post(
    "",
    response_model=ApiResponse[ReservationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory reservation (owner-scoped idempotency key)",
    responses={
        200: {"description": "Idempotent replay of caller's existing reservation."},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def create_reservation(
    payload: ReservationCreate,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.RESERVATIONS_CREATE, resource_type="reservation")
    ),
    language: str = Depends(get_language),
    order_service: OrderService = Depends(get_order_service),
    service: ReservationService = Depends(get_reservation_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[ReservationResponse]:
    # Verify caller owns the target order (or holds a privileged role) before locking/reserving.
    order_service.get_order(payload.order_id, actor=actor)
    reservation, is_replay = service.create_reservation(
        inventory_id=payload.inventory_id,
        order_id=payload.order_id,
        quantity=payload.quantity,
        idempotency_key=idempotency_key,
        owner_user_id=actor.id,
    )
    if is_replay:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            code="RESERVATION_REPLAYED",
            message=translator.translate("reservation.replayed", language=language),
            data=ReservationResponse.model_validate(reservation),
        )
    audit.record(
        action="reservation.create",
        resource_type="reservation",
        resource_id=str(reservation.id),
        outcome="succeeded",
        actor_id=actor.id,
        actor_role=actor.role,
    )
    return ApiResponse(
        success=True,
        code="RESERVATION_CREATED",
        message=translator.translate("reservation.created", language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[ReservationResponse]],
    summary="List own reservations (all for Admin / Inventory Manager)",
)
def list_reservations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    inventory_id: uuid.UUID | None = Query(default=None),
    order_id: uuid.UUID | None = Query(default=None),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.RESERVATIONS_READ_OWN, resource_type="reservation")
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[PaginatedData[ReservationResponse]]:
    owner_filter = None if is_privileged_role(actor.role) else actor.id
    reservations, total = service.list_reservations(
        page=page,
        page_size=page_size,
        status=status_filter,
        inventory_id=inventory_id,
        order_id=order_id,
        owner_user_id=owner_filter,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="RESERVATIONS_LISTED",
        message=translator.translate("reservation.listed", language=language),
        data=PaginatedData(
            items=[ReservationResponse.model_validate(res) for res in reservations],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


@router.get(
    "/{reservation_id}",
    response_model=ApiResponse[ReservationResponse],
    summary="Retrieve reservation by ID (owner or privileged role)",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.RESERVATIONS_READ_OWN, resource_type="reservation")
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[ReservationResponse]:
    reservation = service.get_reservation(reservation_id)
    _assert_reservation_owner(
        owner_user_id=reservation.owner_user_id,
        actor=actor,
        audit=audit,
        action="reservation.read_denied",
        reservation_id=reservation_id,
    )
    return ApiResponse(
        success=True,
        code="RESERVATION_RETRIEVED",
        message=translator.translate("reservation.retrieved", language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/confirm",
    response_model=ApiResponse[ReservationResponse],
    summary="Confirm active reservation (owner or privileged role)",
)
def confirm_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.RESERVATIONS_MUTATE_OWN, resource_type="reservation")
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[ReservationResponse]:
    existing = service.get_reservation(reservation_id)
    _assert_reservation_owner(
        owner_user_id=existing.owner_user_id,
        actor=actor,
        audit=audit,
        action="reservation.confirm_denied",
        reservation_id=reservation_id,
    )
    reservation, is_replay = service.confirm_reservation(reservation_id)
    if not is_replay:
        audit.record(
            action="reservation.confirm",
            resource_type="reservation",
            resource_id=str(reservation.id),
            outcome="succeeded",
            actor_id=actor.id,
            actor_role=actor.role,
        )
    code = "RESERVATION_ALREADY_CONFIRMED" if is_replay else "RESERVATION_CONFIRMED"
    key = "reservation.already_confirmed" if is_replay else "reservation.confirmed"
    return ApiResponse(
        success=True,
        code=code,
        message=translator.translate(key, language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/cancel",
    response_model=ApiResponse[ReservationResponse],
    summary="Cancel active reservation (owner or privileged role)",
)
def cancel_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.RESERVATIONS_MUTATE_OWN, resource_type="reservation")
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[ReservationResponse]:
    existing = service.get_reservation(reservation_id)
    _assert_reservation_owner(
        owner_user_id=existing.owner_user_id,
        actor=actor,
        audit=audit,
        action="reservation.cancel_denied",
        reservation_id=reservation_id,
    )
    reservation, is_replay = service.cancel_reservation(reservation_id)
    if not is_replay:
        audit.record(
            action="reservation.cancel",
            resource_type="reservation",
            resource_id=str(reservation.id),
            outcome="succeeded",
            actor_id=actor.id,
            actor_role=actor.role,
        )
    code = "RESERVATION_ALREADY_CANCELLED" if is_replay else "RESERVATION_CANCELLED"
    key = "reservation.already_cancelled" if is_replay else "reservation.cancelled"
    return ApiResponse(
        success=True,
        code=code,
        message=translator.translate(key, language=language),
        data=ReservationResponse.model_validate(reservation),
    )
