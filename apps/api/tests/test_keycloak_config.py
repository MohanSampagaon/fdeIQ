import httpx
import pytest
from pydantic import SecretStr

from fdiq.config import Settings
from fdiq.configure_keycloak import configure_identity_providers, identity_provider_configs


def test_social_identity_providers_are_opt_in() -> None:
    settings = Settings(environment="test")
    assert identity_provider_configs(settings) == []

    configured = Settings(
        environment="test",
        google_client_id="google-id",
        google_client_secret=SecretStr("google-secret"),
        microsoft_client_id="microsoft-id",
        microsoft_client_secret=SecretStr("microsoft-secret"),
    )
    providers = identity_provider_configs(configured)
    assert [provider["alias"] for provider in providers] == ["google", "microsoft"]


def test_social_client_id_requires_secret() -> None:
    with pytest.raises(ValueError, match="GOOGLE_CLIENT_SECRET"):
        Settings(environment="test", google_client_id="google-id")
    with pytest.raises(ValueError, match="MICROSOFT_CLIENT_SECRET"):
        Settings(environment="test", microsoft_client_id="microsoft-id")


@pytest.mark.asyncio
async def test_keycloak_broker_configuration_uses_admin_api() -> None:
    seen_requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path.endswith("/protocol/openid-connect/token"):
            return httpx.Response(200, json={"access_token": "local-admin-token"})
        if request.method == "GET":
            return httpx.Response(200, json=[])
        if request.method == "POST":
            return httpx.Response(204)
        return httpx.Response(404)

    settings = Settings(
        environment="test",
        google_client_id="google-id",
        google_client_secret=SecretStr("google-secret"),
    )
    await configure_identity_providers(settings, httpx.MockTransport(handle))

    assert any(
        request.method == "POST" and request.url.path.endswith("/identity-provider/instances")
        for request in seen_requests
    )
    assert all(
        request.headers.get("authorization") == "Bearer local-admin-token"
        for request in seen_requests[1:]
    )
