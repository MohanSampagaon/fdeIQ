import asyncio
import sys

from sqlalchemy import select, text

from fdiq.config import get_settings
from fdiq.db import SessionLocal
from fdiq.models import DemoRecord, Organization
from fdiq.seed_phase_two import seed_phase_two


async def seed() -> None:
    settings = get_settings()
    if settings.environment == "production":
        raise RuntimeError("Seed data is disabled when ENVIRONMENT=production.")
    async with SessionLocal() as session:
        await session.execute(text("SELECT set_config('app.seed_mode', 'true', true)"))
        org = await session.scalar(
            select(Organization).where(Organization.name == "Synthetic Demo Org")
        )
        if org is None:
            org = Organization(name="Synthetic Demo Org", is_synthetic=True)
            session.add(org)
            await session.flush()
        existing = await session.scalar(
            select(DemoRecord.id).where(DemoRecord.kind == "welcome", DemoRecord.org_id == org.id)
        )
        if existing is None:
            session.add(
                DemoRecord(
                    org_id=org.id,
                    kind="welcome",
                    payload={"title": "Sample requirement", "description": "Synthetic demo record"},
                    is_synthetic=True,
                )
            )
        await seed_phase_two(session)
        await session.commit()


if __name__ == "__main__":
    try:
        asyncio.run(seed())
    except Exception as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        raise
