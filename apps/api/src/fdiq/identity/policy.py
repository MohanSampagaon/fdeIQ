from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fdiq.errors import Forbidden

PLATFORM_ROLES = frozenset({"fde", "expert", "admin"})
ORG_ROLES = frozenset({"owner", "member"})


@dataclass(frozen=True)
class Actor:
    id: UUID
    subject: str
    email: str | None
    email_verified: bool
    display_name: str
    roles: frozenset[str]


def has_platform_role(actor: Actor, role: str) -> bool:
    return role in PLATFORM_ROLES and role in actor.roles


def require_platform_role(actor: Actor, role: str) -> None:
    if not has_platform_role(actor, role):
        raise Forbidden("This action requires a platform role you do not have.")


def require_org_role(actual_role: str | None, allowed: frozenset[str]) -> str:
    if actual_role not in ORG_ROLES or actual_role not in allowed:
        raise Forbidden("You do not have permission to access this organization.")
    return actual_role
