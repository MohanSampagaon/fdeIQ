from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.audit.repo import AuditRepo
from fdiq.db import get_session
from fdiq.errors import Conflict, InvalidOperation
from fdiq.fde.repo import FDERepo
from fdiq.fde.schemas import (
    DiscoveryFacets,
    DiscoveryPage,
    FDEProfileRead,
    FDEProfileUpdate,
    VerificationQueueItemRead,
    VerificationReview,
    VerificationStatusRead,
    VerificationTrack,
)
from fdiq.fde.service import MAX_EVIDENCE_SIZE, FDEService
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor, require_platform_role
from fdiq.providers import StorageProvider

router = APIRouter(prefix="/api/v1", tags=["FDE profiles and discovery"])


def get_fde_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FDEService:
    storage: StorageProvider = request.app.state.storage
    return FDEService(FDERepo(session), AuditRepo(session), storage)


ServiceDep = Annotated[FDEService, Depends(get_fde_service)]
ActorDep = Annotated[Actor, Depends(get_actor)]


@router.get("/fde/profile", response_model=FDEProfileRead)
async def get_own_profile(actor: ActorDep, service: ServiceDep) -> FDEProfileRead:
    require_platform_role(actor, "fde")
    return await service.get_profile(actor)


@router.patch("/fde/profile", response_model=FDEProfileRead)
async def update_own_profile(
    body: FDEProfileUpdate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> FDEProfileRead:
    require_platform_role(actor, "fde")
    version = _parse_version(if_match)
    profile = await service.update_profile(
        actor,
        body,
        version,
        request.state.request_id,
    )
    response.headers["ETag"] = f'"{profile.version}"'
    return profile


@router.post("/fde/profile/publish", response_model=FDEProfileRead)
async def publish_own_profile(
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> FDEProfileRead:
    require_platform_role(actor, "fde")
    expected_version = _parse_version(if_match)
    profile = await service.get_profile(actor)
    if profile.version != expected_version:
        raise Conflict("The profile changed; reload it before publishing.")
    published = await service.publish_profile(
        actor,
        request.state.request_id,
        expected_version,
    )
    return published


@router.get("/fde/profile/verifications", response_model=list[VerificationStatusRead])
async def own_verification_statuses(
    actor: ActorDep, service: ServiceDep
) -> list[VerificationStatusRead]:
    require_platform_role(actor, "fde")
    return await service.verification_statuses(actor)


@router.put(
    "/fde/profile/verifications/{track}/evidence",
    response_model=VerificationStatusRead,
)
async def submit_verification_evidence(
    track: VerificationTrack,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    filename: Annotated[str, Header(alias="X-Filename")],
) -> VerificationStatusRead:
    require_platform_role(actor, "fde")
    content_length = request.headers.get("content-length")
    if (
        content_length is not None
        and content_length.isdecimal()
        and int(content_length) > MAX_EVIDENCE_SIZE
    ):
        raise InvalidOperation("Evidence must be no larger than 10 MB.")
    if content_length is not None and not content_length.isdecimal():
        raise InvalidOperation("Content-Length must be a non-negative integer.")
    content_type = request.headers.get("content-type", "").split(";", maxsplit=1)[0].strip().lower()
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_EVIDENCE_SIZE:
            raise InvalidOperation("Evidence must be no larger than 10 MB.")
        chunks.append(chunk)
    return await service.submit_evidence(
        actor,
        track,
        filename,
        content_type,
        b"".join(chunks),
        request.state.request_id,
    )


@router.get("/fde/profile/verifications/{track}/evidence")
async def download_own_verification_evidence(
    track: VerificationTrack,
    actor: ActorDep,
    service: ServiceDep,
) -> Response:
    require_platform_role(actor, "fde")
    data, content_type, filename = await service.download_evidence(actor, actor.id, track)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{quote(filename)}"'},
    )


@router.get(
    "/experts/verifications",
    response_model=list[VerificationQueueItemRead],
)
async def verification_queue(
    actor: ActorDep, service: ServiceDep
) -> list[VerificationQueueItemRead]:
    _require_reviewer(actor)
    return await service.verification_queue()


@router.get("/experts/verifications/{user_id}/{track}/evidence")
async def download_verification_evidence(
    user_id: UUID,
    track: VerificationTrack,
    actor: ActorDep,
    service: ServiceDep,
) -> Response:
    _require_reviewer(actor)
    data, content_type, filename = await service.download_evidence(actor, user_id, track)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{quote(filename)}"'},
    )


@router.post(
    "/experts/verifications/{user_id}/{track}/review",
    response_model=VerificationStatusRead,
)
async def review_verification(
    user_id: UUID,
    track: VerificationTrack,
    body: VerificationReview,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
) -> VerificationStatusRead:
    _require_reviewer(actor)
    return await service.review_verification(
        actor,
        user_id,
        track,
        body,
        request.state.request_id,
    )


@router.get("/discovery/facets", response_model=DiscoveryFacets)
async def discovery_facets(actor: ActorDep, service: ServiceDep) -> DiscoveryFacets:
    return await service.facets()


@router.get("/discovery/engineers", response_model=DiscoveryPage)
async def discover_engineers(
    actor: ActorDep,
    service: ServiceDep,
    query: Annotated[str | None, Query(max_length=100)] = None,
    skill: Annotated[list[UUID] | None, Query()] = None,
    domain: Annotated[list[UUID] | None, Query()] = None,
    product: Annotated[list[UUID] | None, Query()] = None,
    availability: Annotated[str | None, Query(pattern="^(available|limited|unavailable)$")] = None,
    region: Annotated[str | None, Query(max_length=80)] = None,
    timezone: Annotated[str | None, Query(max_length=64)] = None,
    verified_only: bool = False,
    sort: Annotated[str, Query(pattern="^(relevance|recent|completeness)$")] = "relevance",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=2048)] = None,
) -> DiscoveryPage:
    del actor
    return await service.discover(
        query=query,
        skill_ids=skill or [],
        domain_ids=domain or [],
        product_ids=product or [],
        availability=availability,
        region=region,
        timezone=timezone,
        verified_only=verified_only,
        sort=sort,
        limit=limit,
        cursor_token=cursor,
    )


@router.get(
    "/discovery/engineers/{user_id}/verifications",
    response_model=list[VerificationStatusRead],
)
async def public_verification_statuses(
    user_id: UUID, actor: ActorDep, service: ServiceDep
) -> list[VerificationStatusRead]:
    del actor
    return await service.public_verification_statuses(user_id)


def _require_reviewer(actor: Actor) -> None:
    if "admin" in actor.roles:
        require_platform_role(actor, "admin")
        return
    require_platform_role(actor, "expert")


def _parse_version(if_match: str | None) -> int:
    if if_match is None:
        raise HTTPException(status_code=428, detail="If-Match is required.")
    try:
        version = int(if_match.strip('"'))
        if version < 1:
            raise ValueError
        return version
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="If-Match must contain the profile version."
        ) from exc
