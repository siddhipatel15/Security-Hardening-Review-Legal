"""Admin-only security audit log query endpoint (LEX-009)."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_audit_service, get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.audit import AuditLogResponse
from app.schemas.common import ApiResponse, PaginatedData, PaginationMeta
from app.security.permissions import Permission
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[AuditLogResponse]],
    summary="Query sanitized security audit logs (Admin only)",
)
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    action: str | None = Query(default=None, max_length=100),
    outcome: str | None = Query(default=None, max_length=32),
    _: User = Depends(require_permission(Permission.AUDIT_READ, resource_type="audit_log")),
    language: str = Depends(get_language),
    service: AuditService = Depends(get_audit_service),
) -> ApiResponse[PaginatedData[AuditLogResponse]]:
    logs, total = service.list_logs(
        page=page,
        page_size=page_size,
        action=action,
        outcome=outcome,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="AUDIT_LOGS_LISTED",
        message=translator.translate("audit.listed", language=language),
        data=PaginatedData(
            items=[AuditLogResponse.model_validate(entry) for entry in logs],
            pagination=PaginationMeta(
                page=page, page_size=page_size, total=total, total_pages=total_pages
            ),
        ),
    )
