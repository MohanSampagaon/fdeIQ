from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fdiq.account.repo import AccountRepo
from fdiq.audit import service as audit_service
from fdiq.audit.repo import AuditRepo
from fdiq.errors import Conflict, InvalidOperation, NotFound
from fdiq.identity.policy import Actor
from fdiq.models import AccountRequest, User


class AccountService:
    def __init__(self, repository: AccountRepo, audit_repository: AuditRepo) -> None:
        self._repo = repository
        self._audit = audit_repository

    async def get_settings(self, actor: Actor) -> User:
        user = await self._repo.get_user(actor.id)
        if user is None:
            raise NotFound("The account does not exist.")
        return user

    async def update_settings(
        self,
        actor: Actor,
        request_id: str,
        expected_version: int,
        *,
        display_name: str | None,
        language: str | None,
        timezone: str | None,
        notification_preferences: dict[str, bool] | None,
    ) -> User:
        user = await self.get_settings(actor)
        if timezone is not None:
            try:
                ZoneInfo(timezone)
            except ZoneInfoNotFoundError as exc:
                raise InvalidOperation("The timezone is not a recognized IANA timezone.") from exc
        before = {
            "display_name": user.display_name,
            "language": user.language,
            "timezone": user.timezone,
            "notification_preferences": user.notification_preferences,
        }
        updated = await self._repo.update_user(
            user,
            expected_version,
            display_name=display_name,
            language=language,
            timezone=timezone,
            notification_preferences=notification_preferences,
        )
        if not updated:
            raise Conflict("The account settings changed; reload them before editing again.")
        user = await self.get_settings(actor)
        after = {
            "display_name": user.display_name,
            "language": user.language,
            "timezone": user.timezone,
            "notification_preferences": user.notification_preferences,
        }
        await audit_service.record_change(
            self._audit,
            org_id=None,
            actor_user_id=actor.id,
            action="account.settings_updated",
            entity_type="user",
            entity_id=str(user.id),
            before=before,
            after=after,
            request_id=request_id,
        )
        await self._repo.commit()
        return user

    async def request_action(self, actor: Actor, request_id: str, kind: str) -> AccountRequest:
        entry = await self._repo.create_request(actor.id, kind)
        await audit_service.record_change(
            self._audit,
            org_id=None,
            actor_user_id=actor.id,
            action=f"account.{kind}_requested",
            entity_type="account_request",
            entity_id=str(entry.id),
            before=None,
            after={"kind": kind, "status": entry.status},
            request_id=request_id,
        )
        await self._repo.commit()
        return entry

    async def list_requests(self, actor: Actor) -> list[AccountRequest]:
        return await self._repo.list_requests(actor.id)
