"""Admin-only user management REST endpoints (LEX-001)."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import get_language, get_user_service, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.user import UserCreate, UserResponse, UserUpdate
from app.security.permissions import Permission
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.post(
    "",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Provision a new employee account (Admin only)",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def create_user(
    payload: UserCreate,
    actor: User = Depends(require_permission(Permission.USERS_MANAGE, resource_type="user")),
    language: str = Depends(get_language),
    service: UserService = Depends(get_user_service),
) -> ApiResponse[UserResponse]:
    user = service.create_user(payload, actor=actor)
    return ApiResponse(
        success=True,
        code="USER_CREATED",
        message=translator.translate("user.created", language=language),
        data=UserResponse.model_validate(user),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[UserResponse]],
    summary="List employee accounts (Admin only)",
)
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_permission(Permission.USERS_READ, resource_type="user")),
    language: str = Depends(get_language),
    service: UserService = Depends(get_user_service),
) -> ApiResponse[PaginatedData[UserResponse]]:
    users, total = service.list_users(page=page, page_size=page_size)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="USERS_LISTED",
        message=translator.translate("user.listed", language=language),
        data=PaginatedData(
            items=[UserResponse.model_validate(u) for u in users],
            pagination=PaginationMeta(
                page=page, page_size=page_size, total=total, total_pages=total_pages
            ),
        ),
    )


@router.patch(
    "/{user_id}",
    response_model=ApiResponse[UserResponse],
    summary="Update employee role or status (Admin only)",
)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    actor: User = Depends(require_permission(Permission.USERS_MANAGE, resource_type="user")),
    language: str = Depends(get_language),
    service: UserService = Depends(get_user_service),
) -> ApiResponse[UserResponse]:
    user = service.update_user(user_id, payload, actor=actor)
    return ApiResponse(
        success=True,
        code="USER_UPDATED",
        message=translator.translate("user.updated", language=language),
        data=UserResponse.model_validate(user),
    )
