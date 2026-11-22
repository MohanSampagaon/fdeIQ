from __future__ import annotations

from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.identity.auth import AuthenticatedUser
from fdiq.identity.policy import Actor
from fdiq.models import User


async def resolve_actor(session: AsyncSession, identity: AuthenticatedUser) -> Actor:
    email = identity.email.lower() if identity.email else None
    await session.execute(
        text("SELECT set_config('app.idp_subject', :subject, true)"),
        {"subject": identity.subject},
    )
    user = await session.scalar(select(User).where(User.idp_subject == identity.subject))
    if user is None:
        user = User(
            idp_subject=identity.subject,
            email=email,
            email_verified=identity.email_verified,
            display_name=identity.name or identity.username or "",
        )
        session.add(user)
    else:
        user.email = email
        user.email_verified = identity.email_verified
        if identity.name or identity.username:
            user.display_name = identity.name or identity.username or ""
    await session.flush()
    await session.commit()
    await set_user_context(session, user.id, email, identity.roles)
    return Actor(
        id=user.id,
        subject=identity.subject,
        email=email,
        email_verified=identity.email_verified,
        display_name=user.display_name,
        roles=frozenset(identity.roles),
    )


async def set_user_context(
    session: AsyncSession,
    user_id: UUID,
    email: str | None,
    roles: list[str] | frozenset[str],
) -> None:
    await session.execute(
        text(
            "SELECT "
            "set_config('app.user_id', :user_id, true), "
            "set_config('app.user_email', :email, true), "
            "set_config('app.is_platform_admin', :is_admin, true), "
            "set_config('app.is_platform_expert', :is_expert, true)"
        ),
        {
            "user_id": str(user_id),
            "email": email or "",
            "is_admin": "true" if "admin" in roles else "false",
            "is_expert": "true" if {"expert", "admin"} & set(roles) else "false",
        },
    )
