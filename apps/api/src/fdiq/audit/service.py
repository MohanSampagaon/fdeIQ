from collections.abc import Mapping
from typing import cast
from uuid import UUID

from fdiq.audit import repo

REDACTED_KEYS = ("token", "password", "secret", "email", "authorization", "credential")


def redact_snapshot(value: Mapping[str, object] | None) -> dict[str, object] | None:
    if value is None:
        return None

    def redact(item: object, key: str = "") -> object:
        if any(sensitive in key.lower() for sensitive in REDACTED_KEYS):
            return "[REDACTED]"
        if isinstance(item, Mapping):
            mapping = cast(Mapping[str, object], item)
            return {
                str(child_key): redact(child, str(child_key))
                for child_key, child in mapping.items()
            }
        if isinstance(item, list):
            return [redact(child) for child in cast(list[object], item)]
        if item is None or isinstance(item, str | int | float | bool):
            return item
        return str(item)

    return cast(dict[str, object], redact(value))


async def record_change(
    audit_repo: repo.AuditRepo,
    *,
    org_id: UUID | None,
    actor_user_id: UUID,
    action: str,
    entity_type: str,
    entity_id: str,
    before: Mapping[str, object] | None,
    after: Mapping[str, object] | None,
    request_id: str,
) -> None:
    await audit_repo.append(
        org_id=org_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=redact_snapshot(before),
        after=redact_snapshot(after),
        request_id=request_id,
    )
