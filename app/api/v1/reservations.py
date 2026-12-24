"""Concurrency-safe inventory reservation REST endpoints."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.dependencies import get_language, get_reservation_service
from app.i18n.translator import translator
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.reservation import ReservationCreate, ReservationResponse
from app.services.reservation_service import ReservationService

router = APIRouter(prefix="/reservations", tags=["Reservations"])


@router.post(
    "",
    response_model=ApiResponse[ReservationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory reservation",
    description=(
        "Atomically reserves available stock using PostgreSQL row-level locking "
        "(SELECT ... FOR UPDATE). Requires an Idempotency-Key header. "
        "Replaying the same key with an identical payload returns 200 OK with the "
        "existing reservation; reusing the key with a different payload returns 409 Conflict."
    ),
    responses={
        200: {"description": "Idempotent replay of an existing reservation."},
        404: {"model": ErrorResponse, "description": "Inventory or order not found."},
        409: {
            "model": ErrorResponse,
            "description": "Insufficient stock, duplicate order, or idempotency conflict.",
        },
        422: {"model": ErrorResponse, "description": "Validation or missing header error."},
    },
)
def create_reservation(
    payload: ReservationCreate,
    response: Response,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        description="Unique key guaranteeing idempotent reservation creation.",
    ),
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[ReservationResponse]:
    reservation, is_replay = service.create_reservation(
        inventory_id=payload.inventory_id,
        order_id=payload.order_id,
        quantity=payload.quantity,
        idempotency_key=idempotency_key,
    )
    if is_replay:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            code="RESERVATION_REPLAYED",
            message=translator.translate("reservation.replayed", language=language),
            data=ReservationResponse.model_validate(reservation),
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
    summary="List reservations",
)
def list_reservations(
    page: int = Query(default=1, ge=1, description="1-indexed page number."),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)."),
    status_filter: str | None = Query(
        default=None,
        alias="status",
        max_length=20,
        description="Filter by reservation status.",
    ),
    inventory_id: uuid.UUID | None = Query(default=None, description="Filter by inventory ID."),
    order_id: uuid.UUID | None = Query(default=None, description="Filter by order ID."),
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[PaginatedData[ReservationResponse]]:
    reservations, total = service.list_reservations(
        page=page,
        page_size=page_size,
        status=status_filter,
        inventory_id=inventory_id,
        order_id=order_id,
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
    summary="Retrieve reservation by ID",
    responses={404: {"model": ErrorResponse, "description": "Reservation not found."}},
)
def get_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[ReservationResponse]:
    reservation = service.get_reservation(reservation_id)
    return ApiResponse(
        success=True,
        code="RESERVATION_RETRIEVED",
        message=translator.translate("reservation.retrieved", language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/confirm",
    response_model=ApiResponse[ReservationResponse],
    summary="Confirm active reservation",
    description=(
        "Consumes reserved stock permanently and transitions ACTIVE -> CONFIRMED. "
        "Repeating confirmation on an already CONFIRMED reservation is idempotent. "
        "Expired reservations release stock atomically and return 409 Conflict."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Reservation not found."},
        409: {"model": ErrorResponse, "description": "Reservation expired or invalid state."},
    },
)
def confirm_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[ReservationResponse]:
    reservation, is_replay = service.confirm_reservation(reservation_id)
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
    summary="Cancel active reservation",
    description=(
        "Releases reserved stock back to available pool and transitions ACTIVE -> CANCELLED. "
        "Repeating cancellation on an already CANCELLED reservation is idempotent. "
        "If the deadline has already passed, expiration policy applies and returns 409 Conflict."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Reservation not found."},
        409: {"model": ErrorResponse, "description": "Reservation expired or invalid state."},
    },
)
def cancel_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
) -> ApiResponse[ReservationResponse]:
    reservation, is_replay = service.cancel_reservation(reservation_id)
    code = "RESERVATION_ALREADY_CANCELLED" if is_replay else "RESERVATION_CANCELLED"
    key = "reservation.already_cancelled" if is_replay else "reservation.cancelled"
    return ApiResponse(
        success=True,
        code=code,
        message=translator.translate(key, language=language),
        data=ReservationResponse.model_validate(reservation),
    )
