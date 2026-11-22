from typing import cast

from fastapi.testclient import TestClient
from httpx import Response

from fdiq.config import Settings
from fdiq.main import create_app


def test_healthz_includes_request_id() -> None:
    app = create_app(Settings(environment="test"))
    client = TestClient(app)
    with client:
        response = cast(
            Response,
            client.get("/healthz"),  # pyright: ignore[reportUnknownMemberType]
        )
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


def test_healthz_replaces_unsafe_request_id() -> None:
    app = create_app(Settings(environment="test"))
    client = TestClient(app)
    with client:
        response = cast(
            Response,
            client.get(  # pyright: ignore[reportUnknownMemberType]
                "/healthz", headers={"x-request-id": "bad id"}
            ),
        )
    assert response.status_code == 200
    assert response.headers["x-request-id"] != "bad id"


def test_anthropic_without_key_is_allowed_for_fake_fallback() -> None:
    settings = Settings(environment="test", ai_provider="anthropic")
    assert settings.effective_anthropic_api_key is None


def test_anthropic_accepts_canonical_key_name() -> None:
    from pydantic import SecretStr

    settings = Settings(
        environment="test",
        anthropic_api_key=SecretStr("local-test-key"),
    )
    assert settings.effective_anthropic_api_key == SecretStr("local-test-key")


def test_session_info_uses_browser_reachable_keycloak_url() -> None:
    settings = Settings(
        environment="test",
        keycloak_url="http://keycloak:8080",
        keycloak_public_url="http://localhost:8080",
    )
    app = create_app(settings)
    client = TestClient(app)
    with client:
        response = cast(
            Response,
            client.get("/api/v1/session"),  # pyright: ignore[reportUnknownMemberType]
        )
    assert response.status_code == 200
    assert response.json()["login_url"].startswith("http://localhost:8080/realms/fdiq/")


def test_http_errors_use_problem_json() -> None:
    app = create_app(Settings(environment="test"))
    client = TestClient(app)
    with client:
        response = cast(
            Response,
            client.get(  # pyright: ignore[reportUnknownMemberType]
                "/route-that-does-not-exist"
            ),
        )
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["status"] == 404
