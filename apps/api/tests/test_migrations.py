from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from testcontainers.postgres import PostgresContainer

from fdiq.config import get_settings


@pytest.mark.integration
def test_phase_two_migration_creates_schema_and_rls(monkeypatch: pytest.MonkeyPatch) -> None:
    with PostgresContainer(
        "pgvector/pgvector:0.8.0-pg16",
        username="fdiq",
        password="test-password",
        dbname="fdiq_test",
        driver="psycopg",
    ) as postgres:
        sync_url = postgres.get_connection_url()
        async_url = sync_url.replace("postgresql+psycopg://", "postgresql+asyncpg://")
        monkeypatch.setenv("DATABASE_URL", async_url)
        get_settings.cache_clear()
        try:
            api_root = Path(__file__).parents[1]
            config = Config(str(api_root / "alembic.ini"))
            config.set_main_option("script_location", str(api_root / "migrations"))
            config.set_main_option("sqlalchemy.url", async_url.replace("%", "%%"))
            command.upgrade(config, "head")
        finally:
            get_settings.cache_clear()

        with create_engine(sync_url).connect() as connection:
            table_names = set(inspect(connection).get_table_names())
            assert {
                "organizations",
                "demo_records",
                "users",
                "memberships",
                "organization_invitations",
                "audit_logs",
                "account_requests",
                "taxonomy_nodes",
                "fde_profiles",
                "fde_profile_skills",
                "fde_profile_domains",
                "fde_profile_products",
                "fde_projects",
                "fde_verifications",
                "fde_verification_public_statuses",
                "requirements",
                "requirement_turns",
                "requirement_summaries",
                "requirement_tags",
                "requirement_attachments",
                "requirement_comments",
                "ai_usage_events",
                "requirement_notifications",
                "alembic_version",
            } <= table_names
            policies = connection.execute(
                text(
                    "SELECT tablename FROM pg_policies "
                    "WHERE schemaname = 'public' AND tablename IN "
                    "('organizations', 'memberships', 'demo_records', 'fde_profiles', "
                    "'fde_verifications', 'fde_verification_public_statuses', 'taxonomy_nodes', "
                    "'requirements', 'requirement_turns', 'requirement_summaries', "
                    "'requirement_tags', 'requirement_attachments', 'requirement_comments', "
                    "'ai_usage_events', 'requirement_notifications')"
                )
            ).scalars()
            assert {
                "organizations",
                "memberships",
                "demo_records",
                "fde_profiles",
                "fde_verifications",
                "fde_verification_public_statuses",
                "taxonomy_nodes",
                "requirements",
                "requirement_turns",
                "requirement_summaries",
                "requirement_tags",
                "requirement_attachments",
                "requirement_comments",
                "ai_usage_events",
                "requirement_notifications",
            } <= set(policies)
            assert (
                connection.scalar(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
                == "vector"
            )
