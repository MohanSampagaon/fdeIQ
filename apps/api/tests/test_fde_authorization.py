from collections.abc import AsyncIterator, Callable
from typing import cast
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.config import Settings
from fdiq.db import get_session
from fdiq.fde.router import get_fde_service
from fdiq.fde.service import FDEService
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor
from fdiq.main import create_app
from fdiq.taxonomy.router import get_taxonomy_service
from fdiq.taxonomy.service import TaxonomyService

RESOURCE_ID = "00000000-0000-0000-0000-000000000001"
PROFILE_PAYLOAD: dict[str, object] = {
    "headline": "Forward deployed platform engineer",
    "bio": "Experienced engineer delivering reliable production systems to customers.",
    "location": "London",
    "region": "Europe",
    "timezone": "Europe/London",
    "languages": ["English"],
    "availability": "available",
    "capacity_hours": 20,
    "engagement_preferences": ["Remote"],
    "skills": [{"taxonomy_id": RESOURCE_ID, "proficiency": 3}],
    "products": [RESOURCE_ID],
    "projects": [{"title": "Platform launch", "summary": "A production platform launch."}],
}


@pytest.mark.parametrize(
    ("method", "path", "payload", "headers", "content"),
    [
        ("GET", "/api/v1/fde/profile", None, {}, None),
        ("PATCH", "/api/v1/fde/profile", PROFILE_PAYLOAD, {"If-Match": '"1"'}, None),
        ("POST", "/api/v1/fde/profile/publish", None, {"If-Match": '"1"'}, None),
        ("GET", "/api/v1/fde/profile/verifications", None, {}, None),
        (
            "PUT",
            "/api/v1/fde/profile/verifications/identity/evidence",
            None,
            {"X-Filename": "proof.pdf", "Content-Type": "application/pdf"},
            b"%PDF-1.4 test evidence",
        ),
        ("GET", "/api/v1/fde/profile/verifications/identity/evidence", None, {}, None),
        ("GET", "/api/v1/experts/verifications", None, {}, None),
        (
            "GET",
            f"/api/v1/experts/verifications/{RESOURCE_ID}/identity/evidence",
            None,
            {},
            None,
        ),
        (
            "POST",
            f"/api/v1/experts/verifications/{RESOURCE_ID}/identity/review",
            {"status": "verified"},
            {},
            None,
        ),
        ("GET", "/api/v1/taxonomy/admin", None, {}, None),
        (
            "POST",
            "/api/v1/taxonomy",
            {"kind": "skill", "slug": "test-skill", "name": "Test skill"},
            {},
            None,
        ),
        (
            "PATCH",
            f"/api/v1/taxonomy/{RESOURCE_ID}",
            {"name": "Updated taxonomy node"},
            {},
            None,
        ),
    ],
)
def test_customer_cannot_access_fde_reviewer_or_taxonomy_admin_endpoints(
    method: str,
    path: str,
    payload: dict[str, object] | None,
    headers: dict[str, str],
    content: bytes | None,
) -> None:
    actor = Actor(
        id=uuid4(),
        subject="customer-subject",
        email="customer@example.test",
        email_verified=True,
        display_name="Test Customer",
        roles=frozenset({"customer"}),
    )
    app = create_app(Settings(environment="test"))
    app.dependency_overrides[get_actor] = lambda: actor
    app.dependency_overrides[get_fde_service] = lambda: cast(FDEService, object())
    app.dependency_overrides[get_taxonomy_service] = lambda: cast(TaxonomyService, object())

    async def session_override() -> AsyncIterator[AsyncSession]:
        yield cast(AsyncSession, object())

    app.dependency_overrides[get_session] = session_override
    client = TestClient(app)
    with client:
        send = cast(
            Callable[..., Response],
            client.request,  # pyright: ignore[reportUnknownMemberType]
        )
        response = send(
            method,
            path,
            json=payload,
            headers=headers,
            content=content,
        )

    assert response.status_code == 403
