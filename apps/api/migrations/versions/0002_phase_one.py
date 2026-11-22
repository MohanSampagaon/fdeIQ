"""Add Phase 1 identity, organizations, audit, and account settings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_phase_one"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("idp_subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("display_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column(
            "notification_preferences",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("""'{"email": true, "product_updates": false}'::jsonb"""),
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_users_idp_subject", "users", ["idp_subject"], unique=True)
    op.create_index("ix_users_email", "users", ["email"])
    op.add_column(
        "organizations",
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_table(
        "memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("invitation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("org_id", "user_id", name="uq_memberships_org_user"),
        sa.CheckConstraint("role IN ('owner', 'member')", name="ck_memberships_role"),
    )
    op.create_index("ix_memberships_org_id", "memberships", ["org_id"])
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    op.create_table(
        "organization_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_organization_invitations_org_id", "organization_invitations", ["org_id"])
    op.create_index("ix_organization_invitations_email", "organization_invitations", ["email"])
    op.create_foreign_key(
        "fk_memberships_invitation_id",
        "memberships",
        "organization_invitations",
        ["invitation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.String(255), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_audit_logs_org_id", "audit_logs", ["org_id"])
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_table(
        "account_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("kind IN ('export', 'deletion')", name="ck_account_requests_kind"),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'rejected')",
            name="ck_account_requests_status",
        ),
    )
    op.create_index("ix_account_requests_user_id", "account_requests", ["user_id"])

    for table in (
        "users",
        "organizations",
        "memberships",
        "organization_invitations",
        "audit_logs",
        "account_requests",
        "demo_records",
    ):
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')

    op.execute(
        """
        CREATE POLICY users_self ON users
        USING (
          id = nullif(current_setting('app.user_id', true), '')::uuid
          OR idp_subject = current_setting('app.idp_subject', true)
        )
        WITH CHECK (idp_subject = current_setting('app.idp_subject', true))
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_select ON organizations FOR SELECT
        USING (
          id = nullif(current_setting('app.org_id', true), '')::uuid
          OR created_by_user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.seed_mode', true) = 'true'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_insert ON organizations FOR INSERT
        WITH CHECK (
          created_by_user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.seed_mode', true) = 'true'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_update ON organizations FOR UPDATE
        USING (
          id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        WITH CHECK (
          id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_delete ON organizations FOR DELETE
        USING (
          id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_select ON memberships FOR SELECT
        USING (
          user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR org_id = nullif(current_setting('app.org_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_insert ON memberships FOR INSERT
        WITH CHECK (
          (
            user_id = nullif(current_setting('app.user_id', true), '')::uuid
            AND (
              (
                role = 'owner'
                AND EXISTS (
                  SELECT 1 FROM organizations o
                  WHERE o.id = memberships.org_id
                    AND o.created_by_user_id =
                      nullif(current_setting('app.user_id', true), '')::uuid
                )
              )
              OR (
                role = 'member'
                AND invitation_id IS NOT NULL
                AND EXISTS (
                  SELECT 1 FROM organization_invitations i
                  WHERE i.id = memberships.invitation_id
                    AND i.org_id = memberships.org_id
                    AND i.accepted_at IS NOT NULL
                    AND lower(i.email) = lower(current_setting('app.user_email', true))
                )
              )
            )
          )
          OR (
            org_id = nullif(current_setting('app.org_id', true), '')::uuid
            AND current_setting('app.org_role', true) = 'owner'
          )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_update ON memberships FOR UPDATE
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        WITH CHECK (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_delete ON memberships FOR DELETE
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY invitations_select ON organization_invitations FOR SELECT
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          OR lower(email) = lower(current_setting('app.user_email', true))
        )
        """
    )
    op.execute(
        """
        CREATE POLICY invitations_insert ON organization_invitations FOR INSERT
        WITH CHECK (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY invitations_update_owner ON organization_invitations FOR UPDATE
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        WITH CHECK (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          AND current_setting('app.org_role', true) = 'owner'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY invitations_accept ON organization_invitations FOR UPDATE
        USING (
          lower(email) = lower(current_setting('app.user_email', true))
          AND accepted_at IS NULL
        )
        WITH CHECK (
          lower(email) = lower(current_setting('app.user_email', true))
          AND accepted_at IS NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE POLICY audit_logs_member_or_admin ON audit_logs
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          OR actor_user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_admin', true) = 'true'
        )
        WITH CHECK (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          OR actor_user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_admin', true) = 'true'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY account_requests_owner ON account_requests
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (user_id = nullif(current_setting('app.user_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        CREATE POLICY demo_records_org ON demo_records
        USING (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          OR (is_synthetic AND current_setting('app.seed_mode', true) = 'true')
        )
        WITH CHECK (
          org_id = nullif(current_setting('app.org_id', true), '')::uuid
          OR (is_synthetic AND current_setting('app.seed_mode', true) = 'true')
        )
        """
    )


def downgrade() -> None:
    for table, policy in (
        ("demo_records", "demo_records_org"),
        ("account_requests", "account_requests_owner"),
        ("audit_logs", "audit_logs_member_or_admin"),
        ("organization_invitations", "invitations_accept"),
        ("organization_invitations", "invitations_update_owner"),
        ("organization_invitations", "invitations_insert"),
        ("organization_invitations", "invitations_select"),
        ("memberships", "memberships_delete"),
        ("memberships", "memberships_update"),
        ("memberships", "memberships_insert"),
        ("memberships", "memberships_select"),
        ("organizations", "organizations_delete"),
        ("organizations", "organizations_update"),
        ("organizations", "organizations_insert"),
        ("organizations", "organizations_select"),
        ("users", "users_self"),
    ):
        op.execute(f'DROP POLICY "{policy}" ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    op.drop_index("ix_account_requests_user_id", table_name="account_requests")
    op.drop_table("account_requests")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_org_id", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_organization_invitations_email", table_name="organization_invitations")
    op.drop_index("ix_organization_invitations_org_id", table_name="organization_invitations")
    op.drop_constraint("fk_memberships_invitation_id", "memberships", type_="foreignkey")
    op.drop_table("organization_invitations")
    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_index("ix_memberships_org_id", table_name="memberships")
    op.drop_table("memberships")
    op.drop_column("organizations", "created_by_user_id")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_idp_subject", table_name="users")
    op.drop_table("users")
