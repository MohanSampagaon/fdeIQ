from __future__ import annotations

import re
from collections.abc import Mapping
from uuid import uuid4

import httpx
import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from fdiq.account.router import router as account_router
from fdiq.audit.router import router as audit_router
from fdiq.config import Settings, get_settings
from fdiq.db import SessionLocal
from fdiq.errors import DomainError
from fdiq.fde.router import router as fde_router
from fdiq.identity.auth import (
    AuthenticatedUser,
    InvalidAccessToken,
    JwksUnavailable,
    KeycloakTokenVerifier,
    get_authenticated_user,
)
from fdiq.logging_config import configure_logging
from fdiq.orgs.router import router as organizations_router
from fdiq.providers import (
    S3CompatibleStorageProvider,
    SMTPEmailProvider,
    make_embedding_provider,
    make_llm_provider,
)
from fdiq.requirements.router import router as requirements_router
from fdiq.taxonomy.router import router as taxonomy_router

logger = structlog.get_logger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def configure_telemetry(settings: Settings) -> MeterProvider | None:
    endpoint = settings.otel_exporter_otlp_endpoint
    if not endpoint:
        return None
    resource = Resource.create({"service.name": "fdiq-api"})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=_otlp_endpoint(endpoint, "traces")))
    )
    trace.set_tracer_provider(provider)
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=_otlp_endpoint(endpoint, "metrics"))
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)
    return meter_provider


def _otlp_endpoint(endpoint: str, signal: str) -> str:
    base = endpoint.rstrip("/")
    suffix = f"/v1/{signal}"
    return base if base.endswith(suffix) else f"{base}{suffix}"


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)
    meter_provider = configure_telemetry(app_settings)
    app = FastAPI(title=app_settings.app_name, version="0.1.0")
    app.state.settings = app_settings
    app.state.llm = make_llm_provider(app_settings)
    app.state.embeddings = make_embedding_provider(app_settings)
    app.state.email = SMTPEmailProvider(app_settings)
    app.state.storage = S3CompatibleStorageProvider(app_settings)
    token_verifier = KeycloakTokenVerifier(app_settings)
    app.state.token_verifier = token_verifier

    @app.middleware("http")
    async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:  # pyright: ignore[reportUnusedFunction]
        supplied_request_id = request.headers.get("x-request-id", "")
        request_id = (
            supplied_request_id
            if REQUEST_ID_PATTERN.fullmatch(supplied_request_id)
            else str(uuid4())
        )
        request.state.request_id = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        except Exception:
            logger.error("unhandled_request_error", path=request.url.path)
            response = JSONResponse(
                status_code=500,
                media_type="application/problem+json",
                content={
                    "type": "about:blank",
                    "title": "Internal Server Error",
                    "status": 500,
                    "detail": "An unexpected error occurred.",
                    "instance": request.url.path,
                },
            )
        try:
            response.headers["X-Request-ID"] = request_id
        finally:
            structlog.contextvars.clear_contextvars()
        return response

    def problem_response(
        request: Request,
        status: int,
        title: str,
        detail: str,
        headers: Mapping[str, str] | None = None,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            media_type="application/problem+json",
            content={
                "type": "about:blank",
                "title": title,
                "status": status,
                "detail": detail,
                "instance": request.url.path,
            },
            headers=headers,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError) -> Response:  # pyright: ignore[reportUnusedFunction]
        logger.error("database_request_error", path=request.url.path, error_type=type(exc).__name__)
        return problem_response(
            request, 503, "Service Unavailable", "The database is temporarily unavailable."
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:  # pyright: ignore[reportUnusedFunction]
        return problem_response(
            request, 422, "Unprocessable Content", "The request did not match the required schema."
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:  # pyright: ignore[reportUnusedFunction]
        title = "Request Failed"
        detail = exc.detail or title
        return problem_response(request, exc.status_code, title, detail, exc.headers)

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> Response:  # pyright: ignore[reportUnusedFunction]
        return problem_response(request, exc.status_code, exc.title, exc.detail)

    @app.exception_handler(InvalidAccessToken)
    async def invalid_access_token(request: Request, exc: InvalidAccessToken) -> Response:  # pyright: ignore[reportUnusedFunction]
        return problem_response(
            request,
            401,
            "Unauthorized",
            str(exc),
            {"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(JwksUnavailable)
    async def jwks_unavailable(request: Request, exc: JwksUnavailable) -> Response:  # pyright: ignore[reportUnusedFunction]
        logger.error("keycloak_jwks_unavailable", error=str(exc))
        return problem_response(request, 503, "Service Unavailable", str(exc))

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> Response:  # pyright: ignore[reportUnusedFunction]
        checks: dict[str, str] = {}
        try:
            async with SessionLocal() as session:
                await session.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except SQLAlchemyError:
            checks["database"] = "unavailable"
        redis = Redis.from_url(app_settings.redis_url)  # pyright: ignore[reportUnknownMemberType]
        try:
            await redis.ping()  # pyright: ignore[reportUnknownMemberType]
            checks["redis"] = "ok"
        except (RedisError, OSError):
            checks["redis"] = "unavailable"
        finally:
            await redis.aclose()
        try:
            checks["storage"] = "ok" if await app.state.storage.ready() else "unavailable"
        except (httpx.HTTPError, ValueError):
            checks["storage"] = "unavailable"
        status = 200 if all(value == "ok" for value in checks.values()) else 503
        return JSONResponse(
            status_code=status,
            content={"status": "ok" if status == 200 else "not_ready", "checks": checks},
        )

    @app.get("/api/v1/session")
    async def session_info() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {
            "message": "Authentication is provided by the FDIQ Keycloak realm.",
            "login_url": (
                f"{app_settings.keycloak_public_url}/realms/"
                f"{app_settings.keycloak_realm}/protocol/openid-connect/auth"
            ),
        }

    @app.get("/api/v1/session/me", response_model=AuthenticatedUser)
    async def authenticated_session(
        user: AuthenticatedUser = Depends(get_authenticated_user),  # noqa: B008
    ) -> AuthenticatedUser:  # pyright: ignore[reportUnusedFunction]
        return user

    app.include_router(organizations_router)
    app.include_router(account_router)
    app.include_router(audit_router)
    app.include_router(taxonomy_router)
    app.include_router(requirements_router)
    app.include_router(fde_router)
    FastAPIInstrumentor.instrument_app(app, meter_provider=meter_provider)  # pyright: ignore[reportUnknownMemberType]
    return app


app = create_app()
