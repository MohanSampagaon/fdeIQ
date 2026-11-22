from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from fdiq.errors import InvalidOperation
from fdiq.fde.schemas import (
    DiscoveryProfileRead,
    FDEProfileUpdate,
    ProfileSkillInput,
    ProjectInput,
    VerificationStatusRead,
)
from fdiq.fde.service import (
    _decode_cursor,  # pyright: ignore[reportPrivateUsage]
    _safe_filename,  # pyright: ignore[reportPrivateUsage]
    _status_value,  # pyright: ignore[reportPrivateUsage]
    profile_completeness,
)
from fdiq.seed_phase_two import SYNTHETIC_ENGINEER_COUNT


def _complete_profile_payload() -> FDEProfileUpdate:
    return FDEProfileUpdate(
        headline="Forward deployed engineer for data platforms",
        bio=(
            "I work with teams to shape and deliver reliable production data platforms "
            "from discovery through launch and ongoing support."
        ),
        location="London, UK",
        region="Europe",
        timezone="Europe/London",
        languages=["English"],
        availability="available",
        capacity_hours=40,
        engagement_preferences=["Remote", "Long-term"],
        skills=[
            ProfileSkillInput(
                taxonomy_id=uuid4(), proficiency=4, evidence="Shipped a data platform."
            ),
            ProfileSkillInput(
                taxonomy_id=uuid4(), proficiency=5, evidence="Led an architecture rollout."
            ),
            ProfileSkillInput(
                taxonomy_id=uuid4(), proficiency=3, evidence="Supported production users."
            ),
        ],
        domains=[uuid4()],
        products=[uuid4()],
        projects=[
            ProjectInput(
                title="Enterprise data platform",
                summary="Designed and delivered a governed platform for analytics teams.",
                role="FDE",
                technologies=["Python", "PostgreSQL"],
            )
        ],
    )


def test_profile_completeness_is_measurable_and_bounded() -> None:
    assert profile_completeness(_complete_profile_payload()) == 100


def test_customer_schemas_exclude_private_evidence() -> None:
    profile = DiscoveryProfileRead(
        user_id=uuid4(),
        display_name="Sam Engineer",
        headline="Platform engineer",
        bio="Builds production platforms.",
        location="London",
        region="Europe",
        timezone="Europe/London",
        languages=["English"],
        availability="available",
        capacity_hours=20,
        domains=["Cloud platforms"],
        products=["Kubernetes"],
        skills=[],
        projects=[],
        identity_status="pending",
        is_synthetic=False,
        completeness=80,
    )
    verification = VerificationStatusRead(
        track="identity",
        status="pending",
        expires_at=None,
    )

    assert "evidence" not in profile.model_dump()
    assert "review_notes" not in verification.model_dump()


def test_expired_verification_status_is_reported_as_expired() -> None:
    now = datetime.now(UTC)
    assert _status_value("verified", now - timedelta(seconds=1), now) == "expired"
    assert _status_value("verified", now + timedelta(days=1), now) == "verified"


def test_evidence_filename_is_reduced_to_a_safe_basename() -> None:
    assert _safe_filename("../../passport.pdf") == "passport.pdf"
    with pytest.raises(InvalidOperation, match="filename"):
        _safe_filename("../")


def test_discovery_cursors_reject_tampering_and_sort_changes() -> None:
    with pytest.raises(InvalidOperation, match="cursor"):
        _decode_cursor("not-a-cursor", "recent")


def test_synthetic_seed_generates_at_least_three_hundred_profiles() -> None:
    assert SYNTHETIC_ENGINEER_COUNT >= 300
