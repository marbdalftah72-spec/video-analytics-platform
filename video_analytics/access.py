"""Role-based access control for API operations.

Roles form a hierarchy: viewer < operator < admin. This module is a
pure policy check — authentication (who the caller is) belongs to the
host application that embeds the platform.
"""
from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"

    @property
    def rank(self) -> int:
        return {"viewer": 1, "operator": 2, "admin": 3}[self.value]

    @classmethod
    def coerce(cls, value: str | "Role") -> "Role":
        if isinstance(value, cls):
            return value
        return cls(str(value).strip().lower())


class PermissionDenied(PermissionError):
    pass


# Minimum role required per action.
POLICY: dict[str, Role] = {
    "read": Role.VIEWER,
    "report": Role.VIEWER,
    "export": Role.VIEWER,
    "ingest": Role.OPERATOR,
    "acknowledge_alert": Role.OPERATOR,
    "resolve_alert": Role.OPERATOR,
    "manage_cameras": Role.ADMIN,
    "manage_zones": Role.ADMIN,
    "manage_rules": Role.ADMIN,
    "prune": Role.ADMIN,
}


def can(role: str | Role, action: str) -> bool:
    required = POLICY.get(action)
    if required is None:
        return False
    return Role.coerce(role).rank >= required.rank


def require(role: str | Role, action: str) -> None:
    if not can(role, action):
        raise PermissionDenied(
            f"role {Role.coerce(role).value!r} may not perform {action!r} "
            f"(requires {POLICY[action].value!r})")
