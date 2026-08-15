"""Role-based access control — permission matrix."""
from __future__ import annotations

from functools import lru_cache

from app.models.enums import Role

# Action names: <resource>:<verb>
_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.PLATFORM_OWNER: frozenset({"*"}),
    Role.ORG_ADMIN: frozenset(
        {
            "org:manage",
            "org:view",
            "member:manage",
            "member:view",
            "project:manage",
            "project:create",
            "project:view",
            "dataset:manage",
            "dataset:create",
            "dataset:view",
            "record:view",
            "record:manage",
            "rule:manage",
            "rule:create",
            "rule:view",
            "job:manage",
            "job:view",
            "review:manage",
            "review:view",
            "export:manage",
            "export:create",
            "export:view",
            "api_key:manage",
            "webhook:manage",
            "usage:view",
            "audit:view",
            "settings:manage",
            "billing:view",
        }
    ),
    Role.PROJECT_MANAGER: frozenset(
        {
            "project:manage",
            "project:create",
            "project:view",
            "dataset:create",
            "dataset:view",
            "record:view",
            "rule:manage",
            "rule:create",
            "rule:view",
            "job:manage",
            "job:view",
            "review:view",
            "export:create",
            "export:view",
            "usage:view",
        }
    ),
    Role.DATA_ANALYST: frozenset(
        {
            "project:view",
            "dataset:create",
            "dataset:view",
            "record:view",
            "record:manage",
            "rule:view",
            "job:view",
            "export:create",
            "export:view",
            "usage:view",
        }
    ),
    Role.REVIEWER: frozenset(
        {
            "project:view",
            "dataset:view",
            "record:view",
            "review:manage",
            "review:view",
        }
    ),
    Role.VIEWER: frozenset(
        {
            "project:view",
            "dataset:view",
            "record:view",
            "review:view",
            "job:view",
            "usage:view",
        }
    ),
}


@lru_cache(maxsize=64)
def _wildcard_permissions(role: Role) -> frozenset[str]:
    return _PERMISSIONS[role]


def has_permission(role: Role, permission: str) -> bool:
    perms = _PERMISSIONS.get(role, frozenset())
    return bool("*" in perms or permission in perms)


def has_any_permission(role: Role, permissions: list[str]) -> bool:
    return any(has_permission(role, p) for p in permissions)


ROLE_HIERARCHY: dict[Role, int] = {
    Role.PLATFORM_OWNER: 100,
    Role.ORG_ADMIN: 90,
    Role.PROJECT_MANAGER: 70,
    Role.DATA_ANALYST: 50,
    Role.REVIEWER: 40,
    Role.VIEWER: 10,
}


def can_manage_member(actor_role: Role, target_role: Role) -> bool:
    """An admin can manage members with a lower (or equal) rank, never higher."""
    return ROLE_HIERARCHY.get(actor_role, 0) >= ROLE_HIERARCHY.get(target_role, 0)


def get_role(value: str) -> Role:
    try:
        return Role(value)
    except ValueError:
        return Role.VIEWER
