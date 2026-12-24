"""Add users, audit_logs, owner bindings, and scoped idempotency keys.

Revision ID: 0002_security_hardening
Revises: 0001_initial_schema
Create Date: 2026-12-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_security_hardening"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("employee_reference", sa.String(length=100), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.String(length=32),
            nullable=False,
            server_default="LEGAL_ASSISTANT",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "role IN ('ADMIN', 'INVENTORY_MANAGER', 'LAWYER', 'LEGAL_ASSISTANT')",
            name="ck_users_role_valid",
        ),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "actor_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_role", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("sanitized_metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_action_outcome", "audit_logs", ["action", "outcome"])
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])

    # Expand-and-contract: nullable FK preserves compatibility with pre-existing T1 rows.
    op.add_column(
        "orders",
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_orders_owner_user_id_users",
        "orders",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_orders_owner_user_id", "orders", ["owner_user_id"])

    op.add_column(
        "reservations",
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_reservations_owner_user_id_users",
        "reservations",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_reservations_owner_user_id", "reservations", ["owner_user_id"])

    op.drop_constraint("reservations_idempotency_key_key", "reservations", type_="unique")
    op.create_unique_constraint(
        "uq_reservations_owner_idempotency_key",
        "reservations",
        ["owner_user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_reservations_owner_idempotency_key",
        "reservations",
        type_="unique",
    )
    op.create_unique_constraint(
        "reservations_idempotency_key_key",
        "reservations",
        ["idempotency_key"],
    )
    op.drop_index("ix_reservations_owner_user_id", table_name="reservations")
    op.drop_constraint("fk_reservations_owner_user_id_users", "reservations", type_="foreignkey")
    op.drop_column("reservations", "owner_user_id")

    op.drop_index("ix_orders_owner_user_id", table_name="orders")
    op.drop_constraint("fk_orders_owner_user_id_users", "orders", type_="foreignkey")
    op.drop_column("orders", "owner_user_id")

    op.drop_table("audit_logs")
    op.drop_table("users")
