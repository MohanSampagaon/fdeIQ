from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.db import get_session
from fdiq.identity.auth import AuthenticatedUser, get_authenticated_user
from fdiq.identity.policy import Actor
from fdiq.identity.repo import resolve_actor


async def get_actor(
    identity: Annotated[AuthenticatedUser, Depends(get_authenticated_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Actor:
    return await resolve_actor(session, identity)
