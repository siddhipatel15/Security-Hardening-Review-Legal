"""Shared API response envelope and pagination schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ApiResponse[T](BaseModel):
    """Standard success envelope returned by all REST endpoints."""

    success: bool = Field(default=True, examples=[True])
    code: str = Field(..., examples=["RESERVATION_CREATED"])
    message: str = Field(..., examples=["Reservation created successfully."])
    data: T


class ErrorResponse(BaseModel):
    """Standard error envelope returned on business, validation, or system errors."""

    success: bool = Field(default=False, examples=[False])
    code: str = Field(..., examples=["INSUFFICIENT_STOCK"])
    message: str = Field(..., examples=["Insufficient stock available."])
    details: dict[str, Any] = Field(default_factory=dict)


class PaginationMeta(BaseModel):
    """Pagination metadata included with list responses."""

    page: int = Field(..., ge=1, examples=[1])
    page_size: int = Field(..., ge=1, examples=[20])
    total: int = Field(..., ge=0, examples=[6])
    total_pages: int = Field(..., ge=0, examples=[1])


class PaginatedData[T](BaseModel):
    """Container holding paginated items and page metadata."""

    items: list[T]
    pagination: PaginationMeta
