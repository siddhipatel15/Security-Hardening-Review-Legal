"""Database access repository for persistent security audit logs (LEX-009)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


class AuditRepository:
    """Encapsulates append and query operations for audit_logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, entry: AuditLog) -> AuditLog:
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_logs(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        filters = []
        if action:
            filters.append(AuditLog.action == action.strip())
        if outcome:
            filters.append(AuditLog.outcome == outcome.strip())

        count_stmt = select(func.count(AuditLog.id))
        items_stmt = select(AuditLog)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(page_size)
        return list(self.db.execute(items_stmt).scalars().all()), total
