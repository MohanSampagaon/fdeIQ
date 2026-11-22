from uuid import uuid4

import pytest

from fdiq.audit.service import redact_snapshot
from fdiq.errors import Forbidden
from fdiq.identity.policy import Actor, has_platform_role, require_org_role, require_platform_role


def test_platform_roles_are_separate_from_organization_roles() -> None:
    actor = Actor(
        id=uuid4(),
        subject="subject",
        email="user@example.test",
        email_verified=True,
        display_name="User",
        roles=frozenset({"customer"}),
    )
    assert not has_platform_role(actor, "admin")
    with pytest.raises(Forbidden):
        require_platform_role(actor, "admin")
    assert require_org_role("owner", frozenset({"owner"})) == "owner"
    with pytest.raises(Forbidden):
        require_org_role("member", frozenset({"owner"}))


def test_audit_snapshots_redact_credentials_and_personal_email() -> None:
    snapshot = redact_snapshot(
        {
            "display_name": "Test User",
            "email": "user@example.test",
            "nested": {"refresh_token": "do-not-store"},
        }
    )
    assert snapshot == {
        "display_name": "Test User",
        "email": "[REDACTED]",
        "nested": {"refresh_token": "[REDACTED]"},
    }
