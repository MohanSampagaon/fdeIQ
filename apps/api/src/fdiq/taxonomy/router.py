from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.audit import service as audit_service
from fdiq.audit.repo import AuditRepo
from fdiq.db import get_session
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor, require_platform_role
from fdiq.taxonomy.repo import TaxonomyRepo
from fdiq.taxonomy.schemas import TaxonomyNodeCreate, TaxonomyNodeRead, TaxonomyNodeUpdate
from fdiq.taxonomy.service import TaxonomyService

router = APIRouter(prefix="/api/v1/taxonomy", tags=["taxonomy"])


def get_taxonomy_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TaxonomyService:
    return TaxonomyService(TaxonomyRepo(session))


ServiceDep = Annotated[TaxonomyService, Depends(get_taxonomy_service)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
ActorDep = Annotated[Actor, Depends(get_actor)]


@router.get("", response_model=list[TaxonomyNodeRead])
async def list_taxonomy(
    service: ServiceDep,
    kind: Annotated[str | None, Query()] = None,
) -> list[TaxonomyNodeRead]:
    return [TaxonomyNodeRead.model_validate(node) for node in await service.list_nodes(kind)]


@router.get("/admin", response_model=list[TaxonomyNodeRead])
async def list_taxonomy_for_admin(
    actor: ActorDep,
    service: ServiceDep,
    kind: Annotated[str | None, Query()] = None,
) -> list[TaxonomyNodeRead]:
    require_platform_role(actor, "admin")
    nodes = await service.list_nodes(kind, include_inactive=True)
    return [TaxonomyNodeRead.model_validate(node) for node in nodes]


@router.post("", response_model=TaxonomyNodeRead, status_code=status.HTTP_201_CREATED)
async def create_taxonomy_node(
    body: TaxonomyNodeCreate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    session: SessionDep,
) -> TaxonomyNodeRead:
    require_platform_role(actor, "admin")
    node = await service.create(body)
    await audit_service.record_change(
        AuditRepo(session),
        org_id=None,
        actor_user_id=actor.id,
        action="taxonomy.node_created",
        entity_type="taxonomy_node",
        entity_id=str(node.id),
        before=None,
        after={"kind": node.kind, "slug": node.slug, "name": node.name},
        request_id=request.state.request_id,
    )
    await session.commit()
    return TaxonomyNodeRead.model_validate(node)


@router.patch("/{node_id}", response_model=TaxonomyNodeRead)
async def update_taxonomy_node(
    node_id: UUID,
    body: TaxonomyNodeUpdate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    session: SessionDep,
) -> TaxonomyNodeRead:
    require_platform_role(actor, "admin")
    previous = await service.get_node(node_id)
    before = {
        "name": previous.name,
        "description": previous.description,
        "synonyms": previous.synonyms,
        "is_active": previous.is_active,
    }
    node = await service.update(node_id, body)
    await audit_service.record_change(
        AuditRepo(session),
        org_id=None,
        actor_user_id=actor.id,
        action="taxonomy.node_updated",
        entity_type="taxonomy_node",
        entity_id=str(node.id),
        before=before,
        after={
            "kind": node.kind,
            "slug": node.slug,
            "name": node.name,
            "description": node.description,
            "synonyms": node.synonyms,
            "is_active": node.is_active,
        },
        request_id=request.state.request_id,
    )
    await session.commit()
    return TaxonomyNodeRead.model_validate(node)
