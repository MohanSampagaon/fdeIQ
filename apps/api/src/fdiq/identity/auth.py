from __future__ import annotations

import asyncio
import time
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fdiq.config import Settings

JWKS_CACHE_SECONDS = 300
bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    subject: str
    username: str | None = None
    name: str | None = None
    email: str | None = None
    email_verified: bool = False
    roles: list[str]


class RealmAccess(BaseModel):
    roles: list[str] = Field(default_factory=list)


class TokenClaims(BaseModel):
    sub: str
    preferred_username: str | None = None
    name: str | None = None
    email: str | None = None
    email_verified: bool = False
    realm_access: RealmAccess | None = None


class JsonWebKey(BaseModel):
    model_config = ConfigDict(extra="allow")

    kid: str
    kty: str


class JsonWebKeySet(BaseModel):
    keys: list[JsonWebKey]


class InvalidAccessToken(Exception):
    pass


class JwksUnavailable(Exception):
    pass


class KeycloakTokenVerifier:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._jwks_url = (
            f"{settings.keycloak_url.rstrip('/')}/realms/{settings.keycloak_realm}"
            "/protocol/openid-connect/certs"
        )
        self._issuer = (
            f"{settings.keycloak_public_url.rstrip('/')}/realms/{settings.keycloak_realm}"
        )
        self._audience = settings.keycloak_audience
        self._keys: dict[str, jwt.PyJWK] = {}
        self._expires_at = 0.0
        self._lock = asyncio.Lock()
        self._transport = transport

    async def verify(self, token: str) -> AuthenticatedUser:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise InvalidAccessToken("The bearer token is invalid.") from exc

        if header.get("alg") != "RS256":
            raise InvalidAccessToken("The bearer token uses an unsupported algorithm.")
        key_id = header.get("kid")
        if not isinstance(key_id, str) or not key_id:
            raise InvalidAccessToken("The bearer token has no signing key identifier.")

        key = await self._get_key(key_id)
        try:
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.InvalidTokenError as exc:
            raise InvalidAccessToken("The bearer token is invalid or expired.") from exc

        try:
            token_claims = TokenClaims.model_validate(claims)
        except ValidationError as exc:
            raise InvalidAccessToken("The bearer token has invalid claims.") from exc
        return AuthenticatedUser(
            subject=token_claims.sub,
            username=token_claims.preferred_username,
            name=token_claims.name,
            email=token_claims.email,
            email_verified=token_claims.email_verified,
            roles=token_claims.realm_access.roles if token_claims.realm_access else [],
        )

    async def _get_key(self, key_id: str) -> jwt.PyJWK:
        async with self._lock:
            if time.monotonic() >= self._expires_at:
                await self._refresh_keys()
            key = self._keys.get(key_id)
            if key is None:
                raise InvalidAccessToken("The bearer token uses an unknown signing key.")
            return key

    async def _refresh_keys(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0, transport=self._transport) as client:
                response = await client.get(self._jwks_url)
                response.raise_for_status()
                document = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JwksUnavailable("Keycloak signing keys are temporarily unavailable.") from exc

        try:
            jwks = JsonWebKeySet.model_validate(document)
        except ValidationError as exc:
            raise JwksUnavailable("Keycloak returned an invalid signing-key document.") from exc

        keys: dict[str, jwt.PyJWK] = {}
        for raw_key in jwks.keys:
            if raw_key.kty != "RSA":
                continue
            try:
                keys[raw_key.kid] = jwt.PyJWK.from_dict(raw_key.model_dump(), algorithm="RS256")
            except jwt.PyJWTError:
                continue
        if not keys:
            raise JwksUnavailable("Keycloak returned no usable RSA signing keys.")

        self._keys = keys
        self._expires_at = time.monotonic() + JWKS_CACHE_SECONDS


async def get_authenticated_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> AuthenticatedUser:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="A bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    verifier: KeycloakTokenVerifier = request.app.state.token_verifier
    return await verifier.verify(credentials.credentials)
