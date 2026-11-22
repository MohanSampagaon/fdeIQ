from __future__ import annotations

import asyncio
from typing import Any

import httpx
from pydantic import BaseModel, TypeAdapter

from fdiq.config import Settings, get_settings


class AdminToken(BaseModel):
    access_token: str


class IdentityProviderRef(BaseModel):
    alias: str


def identity_provider_configs(settings: Settings) -> list[dict[str, Any]]:
    providers: list[dict[str, Any]] = []
    if settings.google_client_id and settings.google_client_secret:
        providers.append(
            {
                "alias": "google",
                "displayName": "Google",
                "providerId": "google",
                "enabled": True,
                "trustEmail": True,
                "config": {
                    "clientId": settings.google_client_id,
                    "clientSecret": settings.google_client_secret.get_secret_value(),
                    "defaultScope": "openid email profile",
                },
            }
        )
    if settings.microsoft_client_id and settings.microsoft_client_secret:
        providers.append(
            {
                "alias": "microsoft",
                "displayName": "Microsoft",
                "providerId": "microsoft",
                "enabled": True,
                "trustEmail": True,
                "config": {
                    "clientId": settings.microsoft_client_id,
                    "clientSecret": settings.microsoft_client_secret.get_secret_value(),
                    "tenant": settings.microsoft_tenant_id,
                    "defaultScope": "openid profile email",
                },
            }
        )
    return providers


async def configure_identity_providers(
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    base_url = settings.keycloak_url.rstrip("/")
    async with httpx.AsyncClient(timeout=10, transport=transport) as client:
        token_response = await client.post(
            f"{base_url}/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": settings.keycloak_admin_username,
                "password": settings.keycloak_admin_password.get_secret_value(),
            },
        )
        token_response.raise_for_status()
        token = AdminToken.model_validate(token_response.json()).access_token

        headers = {"Authorization": f"Bearer {token}"}
        root = f"{base_url}/admin/realms/{settings.keycloak_realm}/identity-provider/instances"
        existing_response = await client.get(root, headers=headers)
        existing_response.raise_for_status()
        existing = TypeAdapter(list[IdentityProviderRef]).validate_python(existing_response.json())
        aliases = {entry.alias for entry in existing}

        configured = identity_provider_configs(settings)
        enabled_aliases = {provider["alias"] for provider in configured}
        for alias in {"google", "microsoft"} - enabled_aliases:
            if alias in aliases:
                response = await client.delete(f"{root}/{alias}", headers=headers)
                response.raise_for_status()
        for provider in configured:
            alias = provider["alias"]
            if alias in aliases:
                response = await client.put(
                    f"{root}/{alias}",
                    headers=headers,
                    json=provider,
                )
            else:
                response = await client.post(root, headers=headers, json=provider)
            response.raise_for_status()


async def main() -> None:
    await configure_identity_providers(get_settings())


if __name__ == "__main__":
    asyncio.run(main())
