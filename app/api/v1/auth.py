"""Authentication REST endpoints (LEX-001, LEX-006)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    get_auth_service,
    get_client_ip,
    get_current_token_and_user,
    get_current_user,
    get_language,
)
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.user import UserResponse
from app.security.jwt_handler import TokenPayload
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
    summary="Authenticate and obtain a short-lived JWT access token",
    responses={
        401: {"model": ErrorResponse, "description": "Invalid credentials."},
        429: {"model": ErrorResponse, "description": "Too many failed login attempts."},
        503: {"model": ErrorResponse, "description": "Rate-limit store unavailable."},
    },
)
async def login(
    payload: LoginRequest,
    response: Response,
    client_ip: str = Depends(get_client_ip),
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
    service: AuthService = Depends(get_auth_service),
) -> ApiResponse[TokenResponse]:
    token, token_payload, user = await service.authenticate(
        email=payload.email,
        password=payload.password,
        client_ip=client_ip,
    )
    response.headers["Cache-Control"] = "no-store"
    return ApiResponse(
        success=True,
        code="AUTH_LOGIN_SUCCEEDED",
        message=translator.translate("auth.login_succeeded", language=language),
        data=TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in_seconds=settings.access_token_expire_minutes * 60,
            user_id=user.id,
            role=user.role,
            employee_reference=user.employee_reference,
        ),
    )


@router.post(
    "/logout",
    response_model=ApiResponse[dict[str, bool]],
    status_code=status.HTTP_200_OK,
    summary="Revoke the active JWT access token",
)
def logout(
    token_and_user: tuple[TokenPayload, User] = Depends(get_current_token_and_user),
    language: str = Depends(get_language),
    service: AuthService = Depends(get_auth_service),
) -> ApiResponse[dict[str, bool]]:
    token_payload, user = token_and_user
    service.logout(token_payload=token_payload, user=user)
    return ApiResponse(
        success=True,
        code="AUTH_LOGOUT_SUCCEEDED",
        message=translator.translate("auth.logout_succeeded", language=language),
        data={"revoked": True},
    )


@router.get(
    "/me",
    response_model=ApiResponse[UserResponse],
    summary="Return the authenticated employee profile",
)
def get_me(
    current_user: User = Depends(get_current_user),
    language: str = Depends(get_language),
) -> ApiResponse[UserResponse]:
    return ApiResponse(
        success=True,
        code="AUTH_PROFILE_RETRIEVED",
        message=translator.translate("auth.profile_retrieved", language=language),
        data=UserResponse.model_validate(current_user),
    )
