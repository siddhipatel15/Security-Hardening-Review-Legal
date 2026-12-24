"""Role-based access control policy matrix (deny-by-default) (LEX-001, LEX-002)."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    """Supported roles inside the corporate law firm inventory system."""

    ADMIN = "ADMIN"
    INVENTORY_MANAGER = "INVENTORY_MANAGER"
    LAWYER = "LAWYER"
    LEGAL_ASSISTANT = "LEGAL_ASSISTANT"


class Permission(StrEnum):
    """Explicit fine-grained permissions evaluated server-side."""

    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    AUDIT_READ = "audit:read"
    INVENTORY_READ = "inventory:read"
    INVENTORY_CREATE = "inventory:create"
    INVENTORY_UPDATE = "inventory:update"
    INVENTORY_ADJUST_STOCK = "inventory:adjust_stock"
    ORDERS_CREATE = "orders:create"
    ORDERS_READ_OWN = "orders:read_own"
    ORDERS_READ_ALL = "orders:read_all"
    RESERVATIONS_CREATE = "reservations:create"
    RESERVATIONS_READ_OWN = "reservations:read_own"
    RESERVATIONS_READ_ALL = "reservations:read_all"
    RESERVATIONS_MUTATE_OWN = "reservations:mutate_own"
    RESERVATIONS_MUTATE_ALL = "reservations:mutate_all"


ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.ADMIN: frozenset(Permission),
    UserRole.INVENTORY_MANAGER: frozenset(
        {
            Permission.INVENTORY_READ,
            Permission.INVENTORY_CREATE,
            Permission.INVENTORY_UPDATE,
            Permission.INVENTORY_ADJUST_STOCK,
            Permission.ORDERS_CREATE,
            Permission.ORDERS_READ_OWN,
            Permission.ORDERS_READ_ALL,
            Permission.RESERVATIONS_CREATE,
            Permission.RESERVATIONS_READ_OWN,
            Permission.RESERVATIONS_READ_ALL,
            Permission.RESERVATIONS_MUTATE_OWN,
            Permission.RESERVATIONS_MUTATE_ALL,
        }
    ),
    UserRole.LAWYER: frozenset(
        {
            Permission.INVENTORY_READ,
            Permission.ORDERS_CREATE,
            Permission.ORDERS_READ_OWN,
            Permission.RESERVATIONS_CREATE,
            Permission.RESERVATIONS_READ_OWN,
            Permission.RESERVATIONS_MUTATE_OWN,
        }
    ),
    UserRole.LEGAL_ASSISTANT: frozenset(
        {
            Permission.INVENTORY_READ,
            Permission.ORDERS_CREATE,
            Permission.ORDERS_READ_OWN,
            Permission.RESERVATIONS_CREATE,
            Permission.RESERVATIONS_READ_OWN,
            Permission.RESERVATIONS_MUTATE_OWN,
        }
    ),
}

PRIVILEGED_ROLES: frozenset[str] = frozenset(
    {UserRole.ADMIN.value, UserRole.INVENTORY_MANAGER.value}
)


def role_has_permission(role: str, permission: Permission) -> bool:
    """Deny-by-default check returning True only if role explicitly grants permission."""
    try:
        enum_role = UserRole(role.strip().upper())
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(enum_role, frozenset())


def is_privileged_role(role: str) -> bool:
    """Return True if role may inspect/manage resources across all employees."""
    return role.strip().upper() in PRIVILEGED_ROLES
