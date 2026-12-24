"""Order management REST endpoints with server-side ownership enforcement (LEX-001, LEX-002)."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, status

from app.core.dependencies import get_language, get_order_service, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.order import OrderCreate, OrderResponse
from app.security.permissions import Permission
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    response_model=ApiResponse[OrderResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create order bound to authenticated employee",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def create_order(
    payload: OrderCreate,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(require_permission(Permission.ORDERS_CREATE, resource_type="order")),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
) -> ApiResponse[OrderResponse]:
    order = service.create_order(payload, actor=actor)
    return ApiResponse(
        success=True,
        code="ORDER_CREATED",
        message=translator.translate("order.created", language=language),
        data=OrderResponse.model_validate(order),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[OrderResponse]],
    summary="List own orders (all orders for Admin / Inventory Manager)",
)
def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    employee_reference: str | None = Query(default=None, max_length=100),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(require_permission(Permission.ORDERS_READ_OWN, resource_type="order")),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
) -> ApiResponse[PaginatedData[OrderResponse]]:
    orders, total = service.list_orders(
        page=page,
        page_size=page_size,
        status=status_filter,
        employee_reference=employee_reference,
        actor=actor,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="ORDERS_LISTED",
        message=translator.translate("order.listed", language=language),
        data=PaginatedData(
            items=[OrderResponse.model_validate(order) for order in orders],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


@router.get(
    "/{order_id}",
    response_model=ApiResponse[OrderResponse],
    summary="Retrieve order by ID (owner or privileged role)",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_order(
    order_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(require_permission(Permission.ORDERS_READ_OWN, resource_type="order")),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
) -> ApiResponse[OrderResponse]:
    order = service.get_order(order_id, actor=actor)
    return ApiResponse(
        success=True,
        code="ORDER_RETRIEVED",
        message=translator.translate("order.retrieved", language=language),
        data=OrderResponse.model_validate(order),
    )
