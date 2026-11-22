from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.models import AuditLog


class AuditRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(
        self,
        *,
        org_id: UUID | None,
        actor_user_id: UUID | None,
        action: str,
        entity_type: str,
        entity_id: str,
        before: dict[str, object] | None,
        after: dict[str, object] | None,
        request_id: str,
    ) -> AuditLog:
        entry = AuditLog(
            org_id=org_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
            request_id=request_id,
        )
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def list_admin(self, *, limit: int, before: datetime | None) -> list[AuditLog]:
        statement = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        if before is not None:
            statement = statement.where(AuditLog.created_at < before)
        result = await self._session.scalars(statement.limit(limit + 1))
        return list(result)
