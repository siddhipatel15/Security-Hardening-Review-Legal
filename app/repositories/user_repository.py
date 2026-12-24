"""Database access repository for user accounts."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    """Encapsulates SQLAlchemy queries for the users table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()

    def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return self.db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()

    def get_by_employee_reference(self, employee_reference: str) -> User | None:
        return self.db.execute(
            select(User).where(User.employee_reference == employee_reference.strip())
        ).scalar_one_or_none()

    def list_users(self, *, page: int, page_size: int) -> tuple[list[User], int]:
        total = int(self.db.execute(select(func.count(User.id))).scalar_one())
        offset = (page - 1) * page_size
        stmt = select(User).order_by(User.created_at.desc()).offset(offset).limit(page_size)
        return list(self.db.execute(stmt).scalars().all()), total
