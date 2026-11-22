from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.account.repo import AccountRepo
from fdiq.account.schemas import (
    AccountRequestPage,
    AccountRequestRead,
    AccountSettingsRead,
    AccountSettingsUpdate,
)
from fdiq.account.service import AccountService
from fdiq.audit.repo import AuditRepo
from fdiq.db import get_session
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor

router = APIRouter(prefix="/api/v1/account", tags=["account"])


def get_account_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AccountService:
    return AccountService(AccountRepo(session), AuditRepo(session))


ServiceDep = Annotated[AccountService, Depends(get_account_service)]
ActorDep = Annotated[Actor, Depends(get_actor)]


@router.get("/settings", response_model=AccountSettingsRead)
async def account_settings(
    actor: ActorDep, service: ServiceDep, response: Response
) -> AccountSettingsRead:
    settings = await service.get_settings(actor)
    response.headers["ETag"] = f'"{settings.version}"'
    return AccountSettingsRead.model_validate(settings)


@router.patch("/settings", response_model=AccountSettingsRead)
async def update_account_settings(
    body: AccountSettingsUpdate,
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> AccountSettingsRead:
    if if_match is None:
        raise HTTPException(status_code=428, detail="If-Match is required.")
    try:
        expected_version = int(if_match.strip('"'))
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="If-Match must contain the account version.",
        ) from exc
    preferences = (
        body.notification_preferences.model_dump()
        if body.notification_preferences is not None
        else None
    )
    updated = await service.update_settings(
        actor,
        request.state.request_id,
        expected_version,
        display_name=body.display_name,
        language=body.language,
        timezone=body.timezone,
        notification_preferences=preferences,
    )
    response.headers["ETag"] = f'"{updated.version}"'
    return AccountSettingsRead.model_validate(updated)


@router.post(
    "/requests/{kind}",
    response_model=AccountRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def request_account_action(
    kind: Literal["export", "deletion"],
    request: Request,
    actor: ActorDep,
    service: ServiceDep,
) -> AccountRequestRead:
    result = await service.request_action(actor, request.state.request_id, kind)
    return AccountRequestRead.model_validate(result)


@router.get("/requests", response_model=AccountRequestPage)
async def list_account_requests(actor: ActorDep, service: ServiceDep) -> AccountRequestPage:
    requests = await service.list_requests(actor)
    return AccountRequestPage(items=[AccountRequestRead.model_validate(item) for item in requests])
