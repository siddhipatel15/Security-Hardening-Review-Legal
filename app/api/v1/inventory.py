"""Inventory management REST endpoints."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, status

from app.core.dependencies import get_inventory_service, get_language
from app.i18n.translator import translator
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.inventory import (
    InventoryCreate,
    InventoryResponse,
    InventoryUpdate,
    StockAdjustmentRequest,
)
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.post(
    "",
    response_model=ApiResponse[InventoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory item",
    responses={
        409: {"model": ErrorResponse, "description": "Duplicate SKU."},
        422: {"model": ErrorResponse, "description": "Validation error."},
    },
)
def create_inventory(
    payload: InventoryCreate,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
) -> ApiResponse[InventoryResponse]:
    item = service.create_item(payload)
    return ApiResponse(
        success=True,
        code="INVENTORY_CREATED",
        message=translator.translate("inventory.created", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[InventoryResponse]],
    summary="List and search inventory items",
)
def list_inventory(
    page: int = Query(default=1, ge=1, description="1-indexed page number."),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (max 100)."),
    search: str | None = Query(default=None, max_length=100, description="Filter by SKU or name."),
    category: str | None = Query(default=None, max_length=100, description="Filter by category."),
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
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
    summary="Retrieve inventory item by ID",
    responses={404: {"model": ErrorResponse, "description": "Inventory item not found."}},
)
def get_inventory(
    inventory_id: uuid.UUID,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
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
    summary="Update inventory item details",
    responses={404: {"model": ErrorResponse, "description": "Inventory item not found."}},
)
def update_inventory(
    inventory_id: uuid.UUID,
    payload: InventoryUpdate,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
) -> ApiResponse[InventoryResponse]:
    item = service.update_item(inventory_id, payload)
    return ApiResponse(
        success=True,
        code="INVENTORY_UPDATED",
        message=translator.translate("inventory.updated", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{inventory_id}/adjust-stock",
    response_model=ApiResponse[InventoryResponse],
    summary="Adjust total stock safely",
    description=(
        "Modifies total_stock under a PostgreSQL FOR UPDATE lock. "
        "Rejects any adjustment reducing total_stock below reserved_stock."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Inventory item not found."},
        409: {"model": ErrorResponse, "description": "Adjustment below reserved stock."},
    },
)
def adjust_inventory_stock(
    inventory_id: uuid.UUID,
    payload: StockAdjustmentRequest,
    accept_language: str | None = Header(
        default=None, alias="Accept-Language", description="Preferred language (en, hi, gu)."
    ),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
) -> ApiResponse[InventoryResponse]:
    item = service.adjust_stock(inventory_id, payload)
    return ApiResponse(
        success=True,
        code="INVENTORY_STOCK_ADJUSTED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data=InventoryResponse.model_validate(item),
    )
