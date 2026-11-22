from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session
from testcontainers.postgres import PostgresContainer

from fdiq.config import Settings, get_settings
from fdiq.db import get_session
from fdiq.identity.dependencies import get_actor
from fdiq.identity.policy import Actor
from fdiq.main import create_app
from fdiq.models import DemoRecord, Membership, Organization, Requirement, User
from fdiq.providers import LLMCompletion, LLMProvider


class SpyLLMProvider(LLMProvider):
    def __init__(self) -> None:
        self.calls = 0

    async def clarify(self, message: str) -> dict[str, object]:
        self.calls += 1
        return {
            "simulated": True,
            "message": "[Simulated AI] Clarification",
            "questions": ["What outcome should change?"],
        }

    async def complete_json(
        self, system_prompt: str, user_data: dict[str, object]
    ) -> LLMCompletion:
        del system_prompt, user_data
        self.calls += 1
        return LLMCompletion(
            payload={
                "next_question": "What outcome should change?",
                "summary": None,
                "capability_tags": [],
            },
            input_tokens=1,
            output_tokens=1,
            estimated_cost_usd=0,
            simulated=True,
        )


def request(
    client: TestClient,
    method: str,
    path: str,
    json_body: dict[str, str] | None = None,
) -> Response:
    send = cast(Callable[..., Response], client.request)  # pyright: ignore[reportUnknownMemberType]
    return send(method, path, json=json_body)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_org_data_is_isolated_across_search_ai_and_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with PostgresContainer(
        "pgvector/pgvector:0.8.0-pg16",
        username="fdiq",
        password="fdiq-test-password",
        dbname="fdiq_test",
        driver="psycopg",
    ) as postgres:
        sync_url = postgres.get_connection_url()
        async_root_url = sync_url.replace("postgresql+psycopg://", "postgresql+asyncpg://")
        monkeypatch.setenv("DATABASE_URL", async_root_url)
        get_settings.cache_clear()
        engine = None
        try:
            api_root = Path(__file__).parents[1]
            config = Config(str(api_root / "alembic.ini"))
            config.set_main_option("script_location", str(api_root / "migrations"))
            config.set_main_option("sqlalchemy.url", async_root_url.replace("%", "%%"))
            command.upgrade(config, "head")

            user_a, user_b = uuid4(), uuid4()
            org_a, org_b = uuid4(), uuid4()
            requirement_a, requirement_b = uuid4(), uuid4()
            root_engine = create_engine(sync_url)
            try:
                with root_engine.begin() as connection:
                    connection.execute(
                        text(
                            "CREATE ROLE fdiq_runtime LOGIN PASSWORD 'runtime-test-password' "
                            "NOSUPERUSER NOBYPASSRLS"
                        )
                    )
                    connection.execute(text("GRANT USAGE ON SCHEMA public TO fdiq_runtime"))
                    connection.execute(
                        text(
                            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public "
                            "TO fdiq_runtime"
                        )
                    )
                with Session(root_engine) as session:
                    session.add_all(
                        [
                            User(
                                id=user_a,
                                idp_subject="tenant-user-a",
                                email="a@example.test",
                                email_verified=True,
                                display_name="User A",
                            ),
                            User(
                                id=user_b,
                                idp_subject="tenant-user-b",
                                email="b@example.test",
                                email_verified=True,
                                display_name="User B",
                            ),
                            Organization(
                                id=org_a,
                                name="Org A",
                                created_by_user_id=user_a,
                            ),
                            Organization(
                                id=org_b,
                                name="Org B",
                                created_by_user_id=user_b,
                            ),
                            Membership(org_id=org_a, user_id=user_a, role="owner"),
                            Membership(org_id=org_b, user_id=user_b, role="owner"),
                            DemoRecord(
                                org_id=org_a,
                                kind="requirement",
                                payload={"title": "Private A record"},
                            ),
                            DemoRecord(
                                org_id=org_b,
                                kind="requirement",
                                payload={"title": "Private B record"},
                            ),
                            Requirement(
                                id=requirement_a,
                                org_id=org_a,
                                created_by_user_id=user_a,
                                title="Org A private requirement",
                                problem="Org A private requirement problem",
                            ),
                            Requirement(
                                id=requirement_b,
                                org_id=org_b,
                                created_by_user_id=user_b,
                                title="Org B private requirement",
                                problem="Org B private requirement problem",
                            ),
                        ]
                    )
                    session.commit()
            finally:
                root_engine.dispose()

            runtime_url = (
                make_url(sync_url)
                .set(
                    drivername="postgresql+asyncpg",
                    username="fdiq_runtime",
                    password="runtime-test-password",
                )
                .render_as_string(hide_password=False)
            )
            engine = create_async_engine(runtime_url)
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            actor_state = {
                "current": Actor(
                    id=user_a,
                    subject="tenant-user-a",
                    email="a@example.test",
                    email_verified=True,
                    display_name="User A",
                    roles=frozenset({"customer"}),
                )
            }

            async def session_override() -> AsyncIterator[AsyncSession]:
                async with sessions() as session:
                    actor = actor_state["current"]
                    await session.execute(
                        text(
                            "SELECT "
                            "set_config('app.user_id', :user_id, true), "
                            "set_config('app.user_email', :email, true), "
                            "set_config('app.is_platform_admin', 'false', true)"
                        ),
                        {"user_id": str(actor.id), "email": actor.email or ""},
                    )
                    yield session

            async def actor_override() -> Actor:
                return actor_state["current"]

            app = create_app(
                Settings(
                    environment="test",
                    database_url=runtime_url,
                    keycloak_url="http://keycloak:8080",
                    keycloak_public_url="http://localhost:8080",
                )
            )
            llm = SpyLLMProvider()
            app.state.llm = llm
            app.dependency_overrides[get_session] = session_override
            app.dependency_overrides[get_actor] = actor_override

            with TestClient(app) as client:
                own_search = request(client, "GET", f"/api/v1/organizations/{org_a}/search")
                other_search = request(client, "GET", f"/api/v1/organizations/{org_b}/search")
                own_export = request(client, "GET", f"/api/v1/organizations/{org_a}/export")
                other_export = request(client, "GET", f"/api/v1/organizations/{org_b}/export")
                denied_ai = request(
                    client,
                    "POST",
                    f"/api/v1/organizations/{org_b}/ai/clarify",
                    {"message": "Read their data"},
                )
                allowed_ai = request(
                    client,
                    "POST",
                    f"/api/v1/organizations/{org_a}/ai/clarify",
                    {"message": "Clarify our requirement"},
                )
                own_requirements = request(
                    client, "GET", f"/api/v1/organizations/{org_a}/requirements"
                )
                cross_org_requirement = request(
                    client,
                    "GET",
                    f"/api/v1/organizations/{org_a}/requirements/{requirement_b}",
                )

            assert own_search.status_code == 200
            assert "Private A record" in own_search.text
            assert other_search.status_code == 404
            assert own_export.status_code == 200
            assert "Private B record" not in own_export.text
            assert other_export.status_code == 404
            assert denied_ai.status_code == 404
            assert allowed_ai.status_code == 200
            assert llm.calls == 1
            assert own_requirements.status_code == 200
            assert "Org A private requirement" in own_requirements.text
            assert "Org B private requirement" not in own_requirements.text
            assert cross_org_requirement.status_code == 404

            async with sessions() as session:
                await session.execute(
                    text(
                        "SELECT set_config('app.user_id', :user_id, true), "
                        "set_config('app.org_id', :org_id, true)"
                    ),
                    {"user_id": str(user_a), "org_id": str(org_a)},
                )
                visible_records = await session.scalars(select(DemoRecord))
                assert {record.org_id for record in visible_records} == {org_a}
            await engine.dispose()
        finally:
            if engine is not None:
                await engine.dispose()
            get_settings.cache_clear()
