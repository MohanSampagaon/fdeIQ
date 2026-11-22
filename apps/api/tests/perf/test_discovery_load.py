from __future__ import annotations

import math
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from testcontainers.postgres import PostgresContainer

from fdiq.audit.repo import AuditRepo
from fdiq.config import get_settings
from fdiq.fde.repo import FDERepo
from fdiq.fde.service import FDEService
from fdiq.models import FDEProfile
from fdiq.providers import StorageProvider
from fdiq.seed_phase_two import seed_phase_two


class UnusedStorageProvider(StorageProvider):
    async def ready(self) -> bool:
        return True

    async def upload(self, key: str, data: bytes, content_type: str) -> None:
        raise NotImplementedError

    async def download(self, key: str) -> bytes:
        raise NotImplementedError

    async def delete(self, key: str) -> None:
        raise NotImplementedError


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.performance
async def test_discovery_p95_is_under_300ms_with_10k_profiles(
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
        async_url = sync_url.replace("postgresql+psycopg://", "postgresql+asyncpg://")
        monkeypatch.setenv("DATABASE_URL", async_url)
        get_settings.cache_clear()
        api_root = Path(__file__).parents[2]
        config = Config(str(api_root / "alembic.ini"))
        config.set_main_option("script_location", str(api_root / "migrations"))
        config.set_main_option("sqlalchemy.url", async_url.replace("%", "%%"))
        command.upgrade(config, "head")

        engine = create_async_engine(async_url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with sessions() as session:
                await session.execute(text("SELECT set_config('app.seed_mode', 'true', true)"))
                await seed_phase_two(session, profile_count=10_000)
                await session.commit()
                count = await session.scalar(
                    select(func.count())
                    .select_from(FDEProfile)
                    .where(FDEProfile.status == "published")
                )
                assert count == 10_000

                search = FDEService(
                    FDERepo(session),
                    audit_repository=AuditRepo(session),
                    storage=UnusedStorageProvider(),
                )
                for _ in range(5):
                    page = await search.discover(
                        query="production",
                        skill_ids=[],
                        domain_ids=[],
                        product_ids=[],
                        availability=None,
                        region=None,
                        timezone=None,
                        verified_only=False,
                        sort="relevance",
                        limit=20,
                        cursor_token=None,
                    )
                    assert page.items

                durations: list[float] = []
                for _ in range(30):
                    start = time.perf_counter()
                    page = await search.discover(
                        query="production",
                        skill_ids=[],
                        domain_ids=[],
                        product_ids=[],
                        availability=None,
                        region=None,
                        timezone=None,
                        verified_only=False,
                        sort="relevance",
                        limit=20,
                        cursor_token=None,
                    )
                    durations.append(time.perf_counter() - start)
                    assert len(page.items) == 20

                p95 = sorted(durations)[math.ceil(0.95 * len(durations)) - 1]
                assert p95 < 0.3, f"10k-profile discovery p95 was {p95 * 1000:.1f} ms"
        finally:
            await engine.dispose()
            get_settings.cache_clear()
