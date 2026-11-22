from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fdiq.audit import service as audit_service
from fdiq.audit.repo import AuditRepo
from fdiq.errors import Conflict, Forbidden, NotFound
from fdiq.identity.policy import Actor, require_org_role
from fdiq.orgs.repo import OrganizationRepo, hash_invitation_token
from fdiq.providers import EmailProvider, LLMProvider


@dataclass(frozen=True)
class CreatedInvitation:
    email: str
    expires_at: datetime


class OrganizationService:
    def __init__(
        self,
        repository: OrganizationRepo,
        audit_repository: AuditRepo,
        email_provider: EmailProvider,
        web_url: str,
    ) -> None:
        self._repo = repository
        self._audit = audit_repository
        self._email = email_provider
        self._web_url = web_url.rstrip("/")

    async def list_for_user(self, actor: Actor) -> list[tuple[Any, str]]:
        memberships = await self._repo.memberships_for_user(actor.id)
        organizations: list[tuple[Any, str]] = []
        for membership in memberships:
            await self._repo.set_org_context(membership.org_id, membership.role)
            organization = await self._repo.get_organization(membership.org_id)
            if organization is not None:
                organizations.append((organization, membership.role))
        return organizations

    async def create(self, actor: Actor, name: str, request_id: str) -> tuple[Any, str]:
        organization = await self._repo.create_organization(name.strip(), actor.id)
        await self._repo.set_org_context(organization.id, "owner")
        await audit_service.record_change(
            self._audit,
            org_id=organization.id,
            actor_user_id=actor.id,
            action="organization.created",
            entity_type="organization",
            entity_id=str(organization.id),
            before=None,
            after={"name": organization.name},
            request_id=request_id,
        )
        await self._repo.commit()
        return organization, "owner"

    async def create_invitation(
        self,
        actor: Actor,
        org_id: UUID,
        email: str,
        request_id: str,
    ) -> CreatedInvitation:
        membership = await self._require_membership(actor, org_id)
        require_org_role(membership.role, frozenset({"owner"}))
        normalized_email = email.strip().lower()
        raw_token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(days=7)
        invitation = await self._repo.create_invitation(
            org_id=org_id,
            invited_by_user_id=actor.id,
            email=normalized_email,
            token_hash=hash_invitation_token(raw_token),
            expires_at=expires_at,
        )
        await audit_service.record_change(
            self._audit,
            org_id=org_id,
            actor_user_id=actor.id,
            action="organization.invitation_created",
            entity_type="invitation",
            entity_id=str(invitation.id),
            before=None,
            after={"email": normalized_email, "expires_at": expires_at.isoformat()},
            request_id=request_id,
        )
        invitation_url = f"{self._web_url}/invite/{raw_token}"
        await self._email.send(
            normalized_email,
            "You have been invited to join an FDIQ organization",
            f"Accept the invitation within seven days: {invitation_url}",
        )
        await self._repo.commit()
        return CreatedInvitation(email=normalized_email, expires_at=expires_at)

    async def accept_invitation(self, actor: Actor, raw_token: str, request_id: str) -> UUID:
        if not actor.email or not actor.email_verified:
            raise Forbidden("Verify your email address before accepting an invitation.")
        invitation = await self._repo.invitation_for_acceptance(
            hash_invitation_token(raw_token), actor.email
        )
        if invitation is None:
            raise NotFound("The invitation is invalid or does not match your verified email.")
        if invitation.accepted_at is not None or invitation.expires_at <= datetime.now(UTC):
            raise Conflict("The invitation has already been accepted or has expired.")
        existing = await self._repo.get_membership(invitation.org_id, actor.id)
        if existing is not None:
            raise Conflict("You are already a member of this organization.")

        await self._repo.set_org_context(invitation.org_id, "member")
        membership = await self._repo.accept_invitation(invitation, actor.id)
        await audit_service.record_change(
            self._audit,
            org_id=invitation.org_id,
            actor_user_id=actor.id,
            action="organization.invitation_accepted",
            entity_type="membership",
            entity_id=str(membership.id),
            before=None,
            after={"role": "member"},
            request_id=request_id,
        )
        await self._repo.commit()
        return invitation.org_id

    async def list_members(self, actor: Actor, org_id: UUID) -> list[tuple[UUID, str]]:
        await self._require_membership(actor, org_id)
        members = await self._repo.memberships_in_org(org_id)
        return [(entry.user_id, entry.role) for entry in members]

    async def search(self, actor: Actor, org_id: UUID, query: str | None) -> list[Any]:
        membership = await self._require_membership(actor, org_id)
        require_org_role(membership.role, frozenset({"owner", "member"}))
        return await self._repo.search_records(org_id, query)

    async def export(self, actor: Actor, org_id: UUID) -> dict[str, Any]:
        membership = await self._require_membership(actor, org_id)
        require_org_role(membership.role, frozenset({"owner", "member"}))
        organization = await self._repo.get_organization(org_id)
        if organization is None:
            raise NotFound("The organization does not exist.")
        memberships = await self._repo.memberships_in_org(org_id)
        records = await self._repo.search_records(org_id, None)
        return {
            "organization": organization,
            "role": membership.role,
            "members": memberships,
            "records": records,
        }

    async def clarify(
        self,
        actor: Actor,
        org_id: UUID,
        message: str,
        provider: LLMProvider,
    ) -> dict[str, Any]:
        membership = await self._require_membership(actor, org_id)
        require_org_role(membership.role, frozenset({"owner", "member"}))
        return await provider.clarify(message)

    async def _require_membership(self, actor: Actor, org_id: UUID):
        membership = await self._repo.get_membership(org_id, actor.id)
        if membership is None:
            raise NotFound("The organization does not exist.")
        await self._repo.set_org_context(org_id, membership.role)
        return membership
