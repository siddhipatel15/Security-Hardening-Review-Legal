"""User administration service with Argon2id hashing and audit logging."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateEmail, UserNotFound
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate, UserUpdate
from app.security.password_hashing import hash_password
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now


class UserService:
    """Admin-only user lifecycle management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = UserRepository(db)
        self.audit = AuditService(db)

    def create_user(self, payload: UserCreate, *, actor: User) -> User:
        user = User(
            full_name=payload.full_name,
            email=payload.email,
            employee_reference=payload.employee_reference,
            password_hash=hash_password(payload.password),
            role=payload.role.value,
            is_active=True,
        )
        try:
            self.repo.add(user)
            self.audit.record(
                action="users.create",
                resource_type="user",
                resource_id=str(user.id),
                outcome="succeeded",
                actor_id=actor.id,
                actor_role=actor.role,
                metadata={
                    "assigned_role": user.role,
                    "employee_reference": user.employee_reference,
                },
                commit=False,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateEmail(details={"email": payload.email}) from exc
        return user

    def list_users(self, *, page: int, page_size: int) -> tuple[list[User], int]:
        return self.repo.list_users(page=page, page_size=page_size)

    def update_user(self, user_id: uuid.UUID, payload: UserUpdate, *, actor: User) -> User:
        user = self.repo.get_by_id(user_id)
        if user is None:
            raise UserNotFound(details={"user_id": str(user_id)})

        changes: dict[str, object] = {}
        if payload.full_name is not None:
            user.full_name = payload.full_name
            changes["full_name_updated"] = True
        if payload.role is not None and payload.role.value != user.role:
            changes["previous_role"] = user.role
            changes["new_role"] = payload.role.value
            user.role = payload.role.value
        if payload.is_active is not None and payload.is_active != user.is_active:
            changes["is_active"] = payload.is_active
            user.is_active = payload.is_active
        user.updated_at = utc_now()

        self.audit.record(
            action="users.update",
            resource_type="user",
            resource_id=str(user.id),
            outcome="succeeded",
            actor_id=actor.id,
            actor_role=actor.role,
            metadata=changes,
            commit=False,
        )
        self.db.commit()
        return user
