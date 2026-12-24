"""Persistent security audit logging service (LEX-009)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger, request_id_var
from app.models.audit_log import AuditLog
from app.repositories.audit_repository import AuditRepository
from app.security.redaction import sanitize_metadata

logger = get_logger(__name__)


class AuditService:
    """Writes sanitized security audit events to PostgreSQL and structured logs."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AuditRepository(db)

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        outcome: str,
        actor_id: uuid.UUID | None = None,
        actor_role: str | None = None,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> AuditLog | None:
        """Record an audit entry without allowing secrets/tokens into storage."""
        req_id = request_id_var.get()
        clean_meta = sanitize_metadata(metadata)
        entry = AuditLog(
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            request_id=req_id,
            sanitized_metadata=clean_meta,
        )
        try:
            self.repo.add(entry)
            if commit:
                self.db.commit()
        except Exception:
            if commit:
                self.db.rollback()
            logger.error(
                "Failed to persist audit log entry",
                extra={
                    "operation": action,
                    "resource_type": resource_type,
                    "outcome": "audit_write_error",
                },
            )
            return None

        logger.info(
            "Security audit event",
            extra={
                "operation": action,
                "actor_id": str(actor_id) if actor_id else None,
                "actor_role": actor_role,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "outcome": outcome,
            },
        )
        return entry

    def list_logs(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        return self.repo.list_logs(
            page=page,
            page_size=page_size,
            action=action,
            outcome=outcome,
        )
