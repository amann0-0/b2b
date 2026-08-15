"""Unit tests: RBAC permission matrix and password security."""

from app.core.rbac import can_manage_member, has_permission
from app.core.security import hash_password, verify_password
from app.models.enums import Role


def test_admin_has_all_core_permissions():
    for perm in ("project:create", "dataset:manage", "rule:manage", "review:manage", "api_key:manage"):
        assert has_permission(Role.ORG_ADMIN, perm)


def test_viewer_is_read_only():
    assert has_permission(Role.VIEWER, "project:view")
    assert not has_permission(Role.VIEWER, "project:create")
    assert not has_permission(Role.VIEWER, "dataset:manage")
    assert not has_permission(Role.VIEWER, "review:manage")


def test_reviewer_scope():
    assert has_permission(Role.REVIEWER, "review:manage")
    assert has_permission(Role.REVIEWER, "record:view")
    assert not has_permission(Role.REVIEWER, "export:create")
    assert not has_permission(Role.REVIEWER, "rule:manage")


def test_analyst_scope():
    assert has_permission(Role.DATA_ANALYST, "dataset:create")
    assert has_permission(Role.DATA_ANALYST, "record:manage")
    assert not has_permission(Role.DATA_ANALYST, "member:manage")
    assert not has_permission(Role.DATA_ANALYST, "review:manage")


def test_platform_owner_wildcard():
    assert has_permission(Role.PLATFORM_OWNER, "anything:at_all")


def test_manage_member_hierarchy():
    assert can_manage_member(Role.ORG_ADMIN, Role.VIEWER)
    assert can_manage_member(Role.ORG_ADMIN, Role.PROJECT_MANAGER)
    assert not can_manage_member(Role.PROJECT_MANAGER, Role.ORG_ADMIN)
    assert not can_manage_member(Role.VIEWER, Role.DATA_ANALYST)


def test_password_hashing_roundtrip():
    h = hash_password("correct horse battery staple")
    assert h != "correct horse battery staple"
    assert verify_password("correct horse battery staple", h)
    assert not verify_password("wrong password", h)


def test_password_hash_is_argon2():
    h = hash_password("something")
    assert h.startswith("$argon2")
