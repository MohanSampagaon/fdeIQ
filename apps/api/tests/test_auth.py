import base64
import time
from collections.abc import Callable
from typing import cast

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from httpx import Response

from fdiq.config import Settings
from fdiq.identity.auth import InvalidAccessToken, KeycloakTokenVerifier
from fdiq.main import create_app


def _encode_integer(value: int) -> str:
    encoded = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii")


@pytest.mark.asyncio
async def test_verifies_keycloak_signature_issuer_audience_and_roles() -> None:
    settings = Settings(
        environment="test",
        keycloak_url="http://keycloak:8080",
        keycloak_public_url="http://localhost:8080",
        keycloak_realm="fdiq",
        keycloak_audience="fdiq-api",
    )
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_numbers = private_key.public_key().public_numbers()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "keys": [
                    {
                        "kty": "RSA",
                        "kid": "local-key",
                        "alg": "RS256",
                        "n": _encode_integer(public_numbers.n),
                        "e": _encode_integer(public_numbers.e),
                    }
                ]
            },
        )
    )
    verifier = KeycloakTokenVerifier(settings, transport=transport)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "http://localhost:8080/realms/fdiq",
            "aud": "fdiq-api",
            "sub": "user-123",
            "iat": now,
            "exp": now + 300,
            "preferred_username": "customer",
            "email": "customer@fdiq.local",
            "realm_access": {"roles": ["customer"]},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "local-key"},
    )

    user = await verifier.verify(token)

    assert user.subject == "user-123"
    assert user.username == "customer"
    assert user.roles == ["customer"]

    wrong_audience = jwt.encode(
        {
            "iss": "http://localhost:8080/realms/fdiq",
            "aud": "another-api",
            "sub": "user-123",
            "iat": now,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "local-key"},
    )
    with pytest.raises(InvalidAccessToken):
        await verifier.verify(wrong_audience)

    wrong_signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged_token = jwt.encode(
        {
            "iss": "http://localhost:8080/realms/fdiq",
            "aud": "fdiq-api",
            "sub": "user-123",
            "iat": now,
            "exp": now + 300,
        },
        wrong_signer,
        algorithm="RS256",
        headers={"kid": "local-key"},
    )
    with pytest.raises(InvalidAccessToken):
        await verifier.verify(forged_token)


def test_authenticated_session_rejects_missing_bearer_token() -> None:
    app = create_app(Settings(environment="test"))
    client = TestClient(app)
    with client:
        response = cast(
            Response,
            client.get("/api/v1/session/me"),  # pyright: ignore[reportUnknownMemberType]
        )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/v1/organizations", None),
        ("POST", "/api/v1/organizations", {"name": "Acme"}),
        ("POST", "/api/v1/organizations/invitations/accept", {"token": "x" * 40}),
        ("GET", "/api/v1/organizations/00000000-0000-0000-0000-000000000001/members", None),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/invitations",
            {"email": "member@example.test"},
        ),
        ("GET", "/api/v1/organizations/00000000-0000-0000-0000-000000000001/search", None),
        ("GET", "/api/v1/organizations/00000000-0000-0000-0000-000000000001/export", None),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/ai/clarify",
            {"message": "Help me define this"},
        ),
        ("GET", "/api/v1/account/settings", None),
        ("PATCH", "/api/v1/account/settings", {"language": "en"}),
        ("POST", "/api/v1/account/requests/export", None),
        ("POST", "/api/v1/account/requests/deletion", None),
        ("GET", "/api/v1/account/requests", None),
        ("GET", "/api/v1/admin/audit", None),
        ("GET", "/api/v1/taxonomy/admin", None),
        ("POST", "/api/v1/taxonomy", {"kind": "skill", "slug": "python", "name": "Python"}),
        (
            "PATCH",
            "/api/v1/taxonomy/00000000-0000-0000-0000-000000000001",
            {"name": "Updated"},
        ),
        ("GET", "/api/v1/fde/profile", None),
        (
            "PATCH",
            "/api/v1/fde/profile",
            {
                "headline": "Platform engineer",
                "bio": "Experienced engineer delivering reliable platforms.",
                "location": "London",
                "region": "Europe",
                "timezone": "Europe/London",
                "languages": ["English"],
                "availability": "available",
                "capacity_hours": 20,
                "engagement_preferences": ["Remote"],
                "skills": [
                    {
                        "taxonomy_id": "00000000-0000-0000-0000-000000000001",
                        "proficiency": 3,
                    }
                ],
                "products": ["00000000-0000-0000-0000-000000000002"],
                "projects": [
                    {
                        "title": "Project",
                        "summary": "A sufficiently long project summary.",
                    }
                ],
            },
        ),
        ("POST", "/api/v1/fde/profile/publish", None),
        ("GET", "/api/v1/fde/profile/verifications", None),
        (
            "PUT",
            "/api/v1/fde/profile/verifications/identity/evidence",
            None,
        ),
        (
            "GET",
            "/api/v1/fde/profile/verifications/identity/evidence",
            None,
        ),
        ("GET", "/api/v1/experts/verifications", None),
        (
            "GET",
            "/api/v1/experts/verifications/00000000-0000-0000-0000-000000000001/identity/evidence",
            None,
        ),
        (
            "POST",
            "/api/v1/experts/verifications/00000000-0000-0000-0000-000000000001/identity/review",
            {"status": "verified"},
        ),
        ("GET", "/api/v1/discovery/facets", None),
        ("GET", "/api/v1/discovery/engineers", None),
        (
            "GET",
            "/api/v1/discovery/engineers/00000000-0000-0000-0000-000000000001/verifications",
            None,
        ),
        ("GET", "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements", None),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements",
            {"problem": "A sufficiently detailed customer business problem."},
        ),
        (
            "GET",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements/00000000-0000-0000-0000-000000000002",
            None,
        ),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements/00000000-0000-0000-0000-000000000002/clarification/next",
            None,
        ),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements/00000000-0000-0000-0000-000000000002/turns/00000000-0000-0000-0000-000000000003/answer",
            {"answer": "A measurable business answer.", "skip": False},
        ),
        (
            "PATCH",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements/00000000-0000-0000-0000-000000000002/summary",
            {
                "problem": "A detailed business problem statement.",
                "outcome": "A measurable improved business outcome.",
                "scope": "The systems and workflow in current scope.",
                "constraints": "The delivery timeline and constraints.",
            },
        ),
        (
            "POST",
            "/api/v1/organizations/00000000-0000-0000-0000-000000000001/requirements/00000000-0000-0000-0000-000000000002/confirm",
            None,
        ),
        (
            "GET",
            "/api/v1/experts/requirements",
            None,
        ),
        (
            "POST",
            "/api/v1/experts/requirements/00000000-0000-0000-0000-000000000002/review",
            {"decision": "validated"},
        ),
        ("GET", "/api/v1/account/notifications", None),
    ],
)
def test_phase_one_endpoints_reject_missing_bearer_token(
    method: str,
    path: str,
    payload: dict[str, object] | None,
) -> None:
    app = create_app(Settings(environment="test"))
    client = TestClient(app)
    with client:
        request = cast(
            Callable[..., Response],
            client.request,  # pyright: ignore[reportUnknownMemberType]
        )
        headers: dict[str, str] = {}
        if method in {"PATCH", "POST"} and path.endswith("publish"):
            headers["If-Match"] = '"1"'
        if method == "PATCH" and path.endswith(("/settings", "/fde/profile")):
            headers["If-Match"] = '"1"'
        if "evidence" in path and method == "PUT":
            headers.update({"X-Filename": "proof.pdf", "Content-Type": "application/pdf"})
        response = request(
            method,
            path,
            json=payload,
            headers=headers,
        )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["content-type"] == "application/problem+json"
