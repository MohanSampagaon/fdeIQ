from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy import cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import String

from fdiq.models import DemoRecord, Membership, Organization, OrganizationInvitation


class OrganizationRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def set_org_context(self, org_id: UUID, role: str) -> None:
        await self._session.execute(
            text(
                "SELECT "
                "set_config('app.org_id', :org_id, true), "
                "set_config('app.org_role', :role, true)"
            ),
            {"org_id": str(org_id), "role": role},
        )

    async def memberships_for_user(self, user_id: UUID) -> list[Membership]:
        result = await self._session.scalars(
            select(Membership).where(Membership.user_id == user_id).order_by(Membership.created_at)
        )
        return list(result)

    async def get_membership(self, org_id: UUID, user_id: UUID) -> Membership | None:
        return await self._session.scalar(
            select(Membership).where(
                Membership.org_id == org_id,
                Membership.user_id == user_id,
            )
        )

    async def get_organization(self, org_id: UUID) -> Organization | None:
        return await self._session.get(Organization, org_id)

    async def create_organization(self, name: str, user_id: UUID) -> Organization:
        organization = Organization(name=name, created_by_user_id=user_id)
        self._session.add(organization)
        await self._session.flush()
        self._session.add(Membership(org_id=organization.id, user_id=user_id, role="owner"))
        await self._session.flush()
        return organization

    async def create_invitation(
        self,
        *,
        org_id: UUID,
        invited_by_user_id: UUID,
        email: str,
        token_hash: str,
        expires_at: datetime,
    ) -> OrganizationInvitation:
        invitation = OrganizationInvitation(
            org_id=org_id,
            invited_by_user_id=invited_by_user_id,
            email=email,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self._session.add(invitation)
        await self._session.flush()
        return invitation

    async def invitation_for_acceptance(
        self, token_hash: str, email: str
    ) -> OrganizationInvitation | None:
        return await self._session.scalar(
            select(OrganizationInvitation)
            .where(
                OrganizationInvitation.token_hash == token_hash,
                func.lower(OrganizationInvitation.email) == email.lower(),
            )
            .with_for_update()
        )

    async def accept_invitation(
        self, invitation: OrganizationInvitation, user_id: UUID
    ) -> Membership:
        invitation.accepted_at = datetime.now(UTC)
        await self._session.flush()
        membership = Membership(
            org_id=invitation.org_id,
            user_id=user_id,
            role="member",
            invitation_id=invitation.id,
        )
        self._session.add(membership)
        await self._session.flush()
        return membership

    async def memberships_in_org(self, org_id: UUID) -> list[Membership]:
        result = await self._session.scalars(
            select(Membership)
            .where(Membership.org_id == org_id)
            .order_by(Membership.created_at, Membership.id)
        )
        return list(result)

    async def search_records(self, org_id: UUID, query: str | None) -> list[DemoRecord]:
        statement = select(DemoRecord).where(DemoRecord.org_id == org_id)
        if query:
            statement = statement.where(cast(DemoRecord.payload, String).ilike(f"%{query}%"))
        result = await self._session.scalars(statement.order_by(DemoRecord.created_at.desc()))
        return list(result)

    async def commit(self) -> None:
        await self._session.commit()


def hash_invitation_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
