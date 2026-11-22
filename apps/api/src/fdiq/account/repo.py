from __future__ import annotations

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.models import AccountRequest, User


class AccountRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user(self, user_id: UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def update_user(
        self,
        user: User,
        expected_version: int,
        *,
        display_name: str | None,
        language: str | None,
        timezone: str | None,
        notification_preferences: dict[str, bool] | None,
    ) -> bool:
        values: dict[str, object] = {"version": User.version + 1}
        if display_name is not None:
            values["display_name"] = display_name.strip()
        if language is not None:
            values["language"] = language
        if timezone is not None:
            values["timezone"] = timezone
        if notification_preferences is not None:
            values["notification_preferences"] = notification_preferences
        result = await self._session.execute(
            update(User)
            .where(User.id == user.id, User.version == expected_version)
            .values(**values)
        )
        if result.rowcount != 1:
            return False
        await self._session.refresh(user)
        return True

    async def create_request(self, user_id: UUID, kind: str) -> AccountRequest:
        entry = AccountRequest(user_id=user_id, kind=kind, status="pending")
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def list_requests(self, user_id: UUID) -> list[AccountRequest]:
        result = await self._session.scalars(
            select(AccountRequest)
            .where(AccountRequest.user_id == user_id)
            .order_by(AccountRequest.created_at.desc(), AccountRequest.id.desc())
        )
        return list(result)

    async def commit(self) -> None:
        await self._session.commit()
