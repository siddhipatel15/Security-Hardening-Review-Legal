"""Inventory management REST endpoints protected by RBAC and audit logging (LEX-001)."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, status

from app.core.dependencies import (
    get_audit_service,
    get_inventory_service,
    get_language,
    require_permission,
)
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.inventory import (
    InventoryCreate,
    InventoryResponse,
    InventoryUpdate,
    StockAdjustmentRequest,
)
from app.security.permissions import Permission
from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.post(
    "",
    response_model=ApiResponse[InventoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory item (Admin / Inventory Manager)",
    responses={
        401: {"model": ErrorResponse, "description": "Authentication required."},
        403: {"model": ErrorResponse, "description": "Insufficient role permission."},
        409: {"model": ErrorResponse, "description": "Duplicate SKU."},
        422: {"model": ErrorResponse, "description": "Validation error."},
    },
)
def create_inventory(
    payload: InventoryCreate,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.INVENTORY_CREATE, resource_type="inventory")
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[InventoryResponse]:
    item = service.create_item(payload)
    audit.record(
        action="inventory.create",
        resource_type="inventory",
        resource_id=str(item.id),
        outcome="succeeded",
        actor_id=actor.id,
        actor_role=actor.role,
        metadata={"sku": item.sku, "total_stock": item.total_stock},
    )
    return ApiResponse(
        success=True,
        code="INVENTORY_CREATED",
        message=translator.translate("inventory.created", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[InventoryResponse]],
    summary="List and search inventory items (Authenticated users)",
)
def list_inventory(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=100),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    _: User = Depends(require_permission(Permission.INVENTORY_READ, resource_type="inventory")),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
) -> ApiResponse[PaginatedData[InventoryResponse]]:
    items, total = service.list_items(
        page=page,
        page_size=page_size,
        search=search,
        category=category,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="INVENTORY_LISTED",
        message=translator.translate("inventory.listed", language=language),
        data=PaginatedData(
            items=[InventoryResponse.model_validate(item) for item in items],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


@router.get(
    "/{inventory_id}",
    response_model=ApiResponse[InventoryResponse],
    summary="Retrieve inventory item by ID (Authenticated users)",
    responses={404: {"model": ErrorResponse}},
)
def get_inventory(
    inventory_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    _: User = Depends(require_permission(Permission.INVENTORY_READ, resource_type="inventory")),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
) -> ApiResponse[InventoryResponse]:
    item = service.get_item(inventory_id)
    return ApiResponse(
        success=True,
        code="INVENTORY_RETRIEVED",
        message=translator.translate("inventory.retrieved", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.patch(
    "/{inventory_id}",
    response_model=ApiResponse[InventoryResponse],
    summary="Update inventory item details (Admin / Inventory Manager)",
)
def update_inventory(
    inventory_id: uuid.UUID,
    payload: InventoryUpdate,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.INVENTORY_UPDATE, resource_type="inventory")
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[InventoryResponse]:
    item = service.update_item(inventory_id, payload)
    audit.record(
        action="inventory.update",
        resource_type="inventory",
        resource_id=str(item.id),
        outcome="succeeded",
        actor_id=actor.id,
        actor_role=actor.role,
    )
    return ApiResponse(
        success=True,
        code="INVENTORY_UPDATED",
        message=translator.translate("inventory.updated", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{inventory_id}/adjust-stock",
    response_model=ApiResponse[InventoryResponse],
    summary="Adjust total stock safely (Admin / Inventory Manager)",
)
def adjust_inventory_stock(
    inventory_id: uuid.UUID,
    payload: StockAdjustmentRequest,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    actor: User = Depends(
        require_permission(Permission.INVENTORY_ADJUST_STOCK, resource_type="inventory")
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    audit: AuditService = Depends(get_audit_service),
) -> ApiResponse[InventoryResponse]:
    item = service.adjust_stock(inventory_id, payload)
    audit.record(
        action="inventory.adjust_stock",
        resource_type="inventory",
        resource_id=str(item.id),
        outcome="succeeded",
        actor_id=actor.id,
        actor_role=actor.role,
        metadata={"new_total_stock": item.total_stock, "reserved_stock": item.reserved_stock},
    )
    return ApiResponse(
        success=True,
        code="INVENTORY_STOCK_ADJUSTED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data=InventoryResponse.model_validate(item),
    )
