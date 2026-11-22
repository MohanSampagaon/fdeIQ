from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.audit.repo import AuditRepo
from fdiq.db import get_session
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor
from fdiq.orgs.repo import OrganizationRepo
from fdiq.orgs.schemas import (
    ClarifyRequest,
    ClarifyResponse,
    InvitationAccept,
    InvitationCreate,
    InvitationRead,
    MembershipRead,
    OrganizationCreate,
    OrganizationExport,
    OrganizationRead,
    SearchResult,
)
from fdiq.orgs.service import OrganizationService
from fdiq.providers import EmailProvider, LLMProvider

router = APIRouter(prefix="/api/v1", tags=["organizations"])


def get_organization_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OrganizationService:
    email_provider: EmailProvider = request.app.state.email
    settings = request.app.state.settings
    return OrganizationService(
        OrganizationRepo(session),
        AuditRepo(session),
        email_provider,
        settings.web_url,
    )


OrgServiceDep = Annotated[OrganizationService, Depends(get_organization_service)]
ActorDep = Annotated[Actor, Depends(get_actor)]


@router.get("/organizations", response_model=list[OrganizationRead])
async def list_organizations(actor: ActorDep, service: OrgServiceDep) -> list[OrganizationRead]:
    organizations = await service.list_for_user(actor)
    return [
        OrganizationRead(
            id=organization.id,
            name=organization.name,
            role=role,
            created_at=organization.created_at,
        )
        for organization, role in organizations
    ]


@router.post(
    "/organizations",
    response_model=OrganizationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    body: OrganizationCreate,
    request: Request,
    actor: ActorDep,
    service: OrgServiceDep,
) -> OrganizationRead:
    organization, role = await service.create(actor, body.name, request.state.request_id)
    return OrganizationRead(
        id=organization.id,
        name=organization.name,
        role=role,
        created_at=organization.created_at,
    )


@router.post("/organizations/invitations/accept", status_code=status.HTTP_204_NO_CONTENT)
async def accept_invitation(
    body: InvitationAccept,
    request: Request,
    actor: ActorDep,
    service: OrgServiceDep,
) -> None:
    await service.accept_invitation(actor, body.token, request.state.request_id)


@router.get(
    "/organizations/{org_id}/members",
    response_model=list[MembershipRead],
)
async def list_members(
    org_id: UUID,
    actor: ActorDep,
    service: OrgServiceDep,
) -> list[MembershipRead]:
    members = await service.list_members(actor, org_id)
    return [MembershipRead(user_id=user_id, role=role) for user_id, role in members]


@router.post(
    "/organizations/{org_id}/invitations",
    response_model=InvitationRead,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    org_id: UUID,
    body: InvitationCreate,
    request: Request,
    actor: ActorDep,
    service: OrgServiceDep,
) -> InvitationRead:
    invitation = await service.create_invitation(
        actor,
        org_id,
        body.email,
        request.state.request_id,
    )
    return InvitationRead(email=invitation.email, expires_at=invitation.expires_at)


@router.get("/organizations/{org_id}/search", response_model=list[SearchResult])
async def search_organization(
    org_id: UUID,
    actor: ActorDep,
    service: OrgServiceDep,
    query: Annotated[str | None, Query(max_length=100)] = None,
) -> list[SearchResult]:
    records = await service.search(actor, org_id, query)
    return [SearchResult.model_validate(record) for record in records]


@router.get("/organizations/{org_id}/export", response_model=OrganizationExport)
async def export_organization(
    org_id: UUID,
    actor: ActorDep,
    service: OrgServiceDep,
) -> OrganizationExport:
    content = await service.export(actor, org_id)
    organization = content["organization"]
    return OrganizationExport(
        organization=OrganizationRead(
            id=organization.id,
            name=organization.name,
            role=content["role"],
            created_at=organization.created_at,
        ),
        members=[MembershipRead.model_validate(entry) for entry in content["members"]],
        records=[SearchResult.model_validate(entry) for entry in content["records"]],
    )


@router.post(
    "/organizations/{org_id}/ai/clarify",
    response_model=ClarifyResponse,
)
async def clarify(
    org_id: UUID,
    body: ClarifyRequest,
    actor: ActorDep,
    service: OrgServiceDep,
    request: Request,
) -> ClarifyResponse:
    provider: LLMProvider = request.app.state.llm
    result = await service.clarify(actor, org_id, body.message, provider)
    return ClarifyResponse.model_validate(result)
