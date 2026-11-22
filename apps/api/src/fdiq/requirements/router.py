import json
from collections.abc import AsyncIterator
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.ai.service import AIService
from fdiq.audit.repo import AuditRepo
from fdiq.db import get_session
from fdiq.errors import InvalidOperation
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor
from fdiq.providers import LLMProvider
from fdiq.requirements.repo import RequirementRepo
from fdiq.requirements.schemas import (
    ClarificationAnswer,
    ClarificationEvent,
    RequirementAttachmentRead,
    RequirementCommentCreate,
    RequirementCommentRead,
    RequirementCreate,
    RequirementListItem,
    RequirementNotificationRead,
    RequirementRead,
    RequirementReview,
    RequirementSummaryUpdate,
)
from fdiq.requirements.service import MAX_ATTACHMENT_SIZE, RequirementService

router = APIRouter(prefix="/api/v1", tags=["requirements"])


def get_requirement_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RequirementService:
    settings = request.app.state.settings
    provider: LLMProvider = request.app.state.llm
    repo = RequirementRepo(session)
    ai = AIService(
        repo,
        provider,
        provider_name=provider.provider_name,
        model_name=settings.ai_model,
    )
    return RequirementService(
        repo,
        AuditRepo(session),
        ai,
        request.app.state.storage,
        request.app.state.email,
        model_name=settings.ai_model,
    )


ServiceDep = Annotated[RequirementService, Depends(get_requirement_service)]
ActorDep = Annotated[Actor, Depends(get_actor)]


@router.get(
    "/organizations/{org_id}/requirements",
    response_model=list[RequirementListItem],
)
async def list_requirements(
    org_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
    include_archived: bool = False,
) -> list[RequirementListItem]:
    return await service.list_for_org(actor, org_id, include_archived=include_archived)


@router.post(
    "/organizations/{org_id}/requirements",
    response_model=RequirementRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_requirement(
    org_id: UUID,
    body: RequirementCreate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RequirementRead:
    if idempotency_key is not None and not 1 <= len(idempotency_key) <= 128:
        raise InvalidOperation("Idempotency-Key must contain 1 to 128 characters.")
    return await service.create(actor, org_id, body, request.state.request_id, idempotency_key)


@router.get(
    "/organizations/{org_id}/requirements/{requirement_id}",
    response_model=RequirementRead,
)
async def get_requirement(
    org_id: UUID,
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> RequirementRead:
    return await service.get(actor, org_id, requirement_id)


@router.patch(
    "/organizations/{org_id}/requirements/{requirement_id}",
    response_model=RequirementRead,
)
async def edit_requirement(
    org_id: UUID,
    requirement_id: UUID,
    body: RequirementCreate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.edit_problem(
        actor,
        org_id,
        requirement_id,
        body.problem,
        body.title,
        _parse_version(if_match),
        request.state.request_id,
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/resume",
    response_model=RequirementRead,
)
async def resume_requirement(
    org_id: UUID,
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.resume(
        actor,
        org_id,
        requirement_id,
        _parse_version(if_match),
        request.state.request_id,
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/archive",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def archive_requirement(
    org_id: UUID,
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> None:
    await service.archive(
        actor,
        org_id,
        requirement_id,
        _parse_version(if_match),
        request.state.request_id,
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/clarification/next",
    response_class=StreamingResponse,
    responses={
        200: {
            "model": ClarificationEvent,
            "description": "A single clarification event delivered over server-sent events.",
            "content": {"text/event-stream": {}},
        }
    },
)
async def next_clarification(
    org_id: UUID,
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> StreamingResponse:
    event = await service.next_clarification(
        actor, org_id, requirement_id, _parse_version(if_match)
    )

    async def stream() -> AsyncIterator[str]:
        yield f"event: {event.kind}\ndata: {json.dumps(event.model_dump(mode='json'))}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/turns/{turn_id}/answer",
    response_model=RequirementRead,
)
async def answer_clarification(
    org_id: UUID,
    requirement_id: UUID,
    turn_id: UUID,
    body: ClarificationAnswer,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.answer(
        actor,
        org_id,
        requirement_id,
        turn_id,
        body,
        _parse_version(if_match),
    )


@router.patch(
    "/organizations/{org_id}/requirements/{requirement_id}/turns/{turn_id}",
    response_model=RequirementRead,
)
async def edit_clarification_answer(
    org_id: UUID,
    requirement_id: UUID,
    turn_id: UUID,
    body: ClarificationAnswer,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.edit_answer(
        actor,
        org_id,
        requirement_id,
        turn_id,
        body,
        _parse_version(if_match),
    )


@router.patch(
    "/organizations/{org_id}/requirements/{requirement_id}/summary",
    response_model=RequirementRead,
)
async def edit_summary(
    org_id: UUID,
    requirement_id: UUID,
    body: RequirementSummaryUpdate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.edit_summary(
        actor,
        org_id,
        requirement_id,
        body,
        _parse_version(if_match),
        request.state.request_id,
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/confirm",
    response_model=RequirementRead,
)
async def confirm_summary(
    org_id: UUID,
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.confirm_summary(
        actor, org_id, requirement_id, _parse_version(if_match), request.state.request_id
    )


@router.post(
    "/organizations/{org_id}/requirements/{requirement_id}/submit",
    response_model=RequirementRead,
)
async def submit_for_validation(
    org_id: UUID,
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.submit_for_validation(
        actor, org_id, requirement_id, _parse_version(if_match), request.state.request_id
    )


@router.put(
    "/organizations/{org_id}/requirements/{requirement_id}/attachments",
    response_model=RequirementAttachmentRead,
)
async def upload_attachment(
    org_id: UUID,
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    filename: Annotated[str, Header(alias="X-Filename")],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementAttachmentRead:
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdecimal() and int(content_length) > MAX_ATTACHMENT_SIZE:
        raise InvalidOperation("Attachments must be no larger than 10 MB.")
    content_type = request.headers.get("content-type", "").split(";", maxsplit=1)[0].strip().lower()
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_ATTACHMENT_SIZE:
            raise InvalidOperation("Attachments must be no larger than 10 MB.")
        chunks.append(chunk)
    attachment = await service.upload_attachment(
        actor,
        org_id,
        requirement_id,
        filename,
        content_type,
        b"".join(chunks),
        _parse_version(if_match),
    )
    return RequirementAttachmentRead.model_validate(attachment)


@router.get(
    "/organizations/{org_id}/requirements/{requirement_id}/attachments",
    response_model=list[RequirementAttachmentRead],
)
async def list_attachments(
    org_id: UUID,
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> list[RequirementAttachmentRead]:
    entries = await service.list_attachments(actor, org_id, requirement_id)
    return [RequirementAttachmentRead.model_validate(entry) for entry in entries]


@router.get("/organizations/{org_id}/requirements/{requirement_id}/attachments/{attachment_id}")
async def download_attachment(
    org_id: UUID,
    requirement_id: UUID,
    attachment_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> Response:
    data, content_type, filename = await service.download_attachment(
        actor, org_id, requirement_id, attachment_id
    )
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{quote(filename)}"'},
    )


@router.get(
    "/organizations/{org_id}/requirements/{requirement_id}/comments",
    response_model=list[RequirementCommentRead],
)
async def list_requirement_comments(
    org_id: UUID,
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> list[RequirementCommentRead]:
    return await service.comments_for_customer(actor, org_id, requirement_id)


@router.get(
    "/experts/requirements",
    response_model=list[RequirementListItem],
)
async def expert_requirement_queue(
    actor: ActorDep,
    service: ServiceDep,
) -> list[RequirementListItem]:
    return await service.expert_queue(actor)


@router.post(
    "/experts/requirements/{requirement_id}/assign",
    response_model=RequirementRead,
)
async def assign_requirement(
    requirement_id: UUID,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.assign_to_self(
        actor,
        requirement_id,
        request.state.request_id,
        _parse_version(if_match),
    )


@router.get(
    "/experts/requirements/{requirement_id}",
    response_model=RequirementRead,
)
async def expert_requirement_detail(
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> RequirementRead:
    return await service.expert_get(actor, requirement_id)


@router.get(
    "/experts/requirements/{requirement_id}/comments",
    response_model=list[RequirementCommentRead],
)
async def list_expert_requirement_comments(
    requirement_id: UUID,
    actor: ActorDep,
    service: ServiceDep,
) -> list[RequirementCommentRead]:
    return await service.comments_for_expert(actor, requirement_id)


@router.post(
    "/experts/requirements/{requirement_id}/comments",
    response_model=RequirementCommentRead,
)
async def add_requirement_comment(
    requirement_id: UUID,
    body: RequirementCommentCreate,
    actor: ActorDep,
    service: ServiceDep,
) -> RequirementCommentRead:
    return await service.add_comment(actor, requirement_id, body)


@router.post(
    "/experts/requirements/{requirement_id}/review",
    response_model=RequirementRead,
)
async def review_requirement(
    requirement_id: UUID,
    body: RequirementReview,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RequirementRead:
    return await service.review(
        actor,
        requirement_id,
        body,
        request.state.request_id,
        _parse_version(if_match),
    )


@router.get(
    "/account/notifications",
    response_model=list[RequirementNotificationRead],
)
async def list_notifications(
    actor: ActorDep, service: ServiceDep
) -> list[RequirementNotificationRead]:
    entries = await service.notifications(actor)
    return [RequirementNotificationRead.model_validate(entry) for entry in entries]


def _parse_version(if_match: str | None) -> int:
    if if_match is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=428, detail="If-Match is required.")
    try:
        version = int(if_match.strip('"'))
    except ValueError as exc:
        raise InvalidOperation("If-Match must contain a numeric requirement version.") from exc
    if version < 1:
        raise InvalidOperation("If-Match must contain a positive requirement version.")
    return version
