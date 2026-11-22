from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.audit.repo import AuditRepo
from fdiq.audit.schemas import AuditLogPage, AuditLogRead
from fdiq.db import get_session
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor, require_platform_role

router = APIRouter(prefix="/api/v1/admin/audit", tags=["audit"])


@router.get("", response_model=AuditLogPage)
async def list_audit_log(
    actor: Annotated[Actor, Depends(get_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: datetime | None = None,
) -> AuditLogPage:
    require_platform_role(actor, "admin")
    rows = await AuditRepo(session).list_admin(limit=limit, before=before)
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    return AuditLogPage(
        items=[AuditLogRead.model_validate(row) for row in page_rows],
        next_cursor=page_rows[-1].created_at.isoformat() if has_more and page_rows else None,
    )
