"""Add requirements, clarification history, validation, and AI usage."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_phase_three"
down_revision = "0003_phase_two"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("requester_email", sa.String(320), nullable=True),
        sa.Column(
            "requester_email_notifications",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="clarifying"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("active_question_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "assigned_expert_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('clarifying', 'summary_review', 'confirmed', 'in_validation', "
            "'validated', 'changes_requested', 'archived')",
            name="ck_requirements_status",
        ),
        sa.CheckConstraint("version > 0", name="ck_requirements_version"),
    )
    op.create_index(
        "ix_requirements_org_status_updated",
        "requirements",
        ["org_id", "status", "updated_at"],
    )
    op.create_index(
        "ix_requirements_assignee_status",
        "requirements",
        ["assigned_expert_user_id", "status"],
    )
    op.create_index(
        "uq_requirements_org_idempotency",
        "requirements",
        ["org_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_table(
        "requirement_turns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("skipped", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ai_simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("requirement_id", "sequence", name="uq_requirement_turn_sequence"),
    )
    op.create_index(
        "ix_requirement_turns_requirement_order",
        "requirement_turns",
        ["requirement_id", "sequence"],
    )
    op.create_foreign_key(
        "fk_requirements_active_question",
        "requirements",
        "requirement_turns",
        ["active_question_id"],
        ["id"],
        use_alter=True,
        ondelete="SET NULL",
    )
    op.create_table(
        "requirement_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("constraints", sa.Text(), nullable=False),
        sa.Column("ai_generated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "edited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("requirement_id", "version", name="uq_requirement_summary_version"),
    )
    op.create_table(
        "requirement_tags",
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "taxonomy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name="ck_requirement_tag_confidence"),
    )
    op.create_index("ix_requirement_tags_requirement", "requirement_tags", ["requirement_id"])
    op.create_table(
        "requirement_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(500), nullable=False, unique=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 10485760", name="ck_requirement_attachment_size"
        ),
    )
    op.create_index(
        "ix_requirement_attachments_requirement", "requirement_attachments", ["requirement_id"]
    )
    op.create_table(
        "requirement_comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("summary_version", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(24), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "section IN ('problem', 'outcome', 'scope', 'constraints', 'general')",
            name="ck_requirement_comment_section",
        ),
    )
    op.create_table(
        "ai_usage_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_ai_usage_org_created", "ai_usage_events", ["org_id", "created_at"])
    op.create_index("ix_ai_usage_events_org_id", "ai_usage_events", ["org_id"])
    op.create_index("ix_ai_usage_events_requirement_id", "ai_usage_events", ["requirement_id"])
    op.create_table(
        "requirement_notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requirement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requirements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    tables = (
        "requirements",
        "requirement_turns",
        "requirement_summaries",
        "requirement_tags",
        "requirement_attachments",
        "requirement_comments",
        "ai_usage_events",
        "requirement_notifications",
    )
    for table in tables:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')

    org_policy = """
      org_id = nullif(current_setting('app.org_id', true), '')::uuid
      AND current_setting('app.org_role', true) IN ('owner', 'member')
    """
    requirement_policy = """
      EXISTS (SELECT 1 FROM requirements r
        WHERE r.id = {table}.requirement_id
          AND ((r.org_id = nullif(current_setting('app.org_id', true), '')::uuid
            AND current_setting('app.org_role', true) IN ('owner', 'member'))
            OR current_setting('app.is_platform_expert', true) = 'true'))
    """
    op.execute(
        f"""
        CREATE POLICY requirements_read ON requirements FOR SELECT
        USING (({org_policy}) OR current_setting('app.is_platform_expert', true) = 'true')
        """
    )
    op.execute(
        f"""
        CREATE POLICY requirements_org_write ON requirements
        USING ({org_policy})
        WITH CHECK ({org_policy})
        """
    )
    op.execute(
        """
        CREATE POLICY requirements_expert_update ON requirements FOR UPDATE
        USING (current_setting('app.is_platform_expert', true) = 'true')
        WITH CHECK (current_setting('app.is_platform_expert', true) = 'true')
        """
    )
    for table in (
        "requirement_turns",
        "requirement_summaries",
        "requirement_tags",
        "requirement_attachments",
        "requirement_comments",
    ):
        policy = requirement_policy.format(table=table)
        op.execute(f'CREATE POLICY "{table}_read" ON "{table}" FOR SELECT USING ({policy})')
        op.execute(
            f'CREATE POLICY "{table}_write" ON "{table}" USING ({policy}) WITH CHECK ({policy})'
        )
    op.execute(
        f"""
        CREATE POLICY ai_usage_events_org ON ai_usage_events
        USING (({org_policy}) OR current_setting('app.is_platform_admin', true) = 'true')
        WITH CHECK ({org_policy})
        """
    )
    op.execute(
        """
        CREATE POLICY requirement_notifications_read ON requirement_notifications FOR SELECT
        USING (recipient_user_id = nullif(current_setting('app.user_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        CREATE POLICY requirement_notifications_write ON requirement_notifications FOR INSERT
        WITH CHECK (current_setting('app.is_platform_expert', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY requirement_notifications_update ON requirement_notifications FOR UPDATE
        USING (recipient_user_id = nullif(current_setting('app.user_id', true), '')::uuid)
        WITH CHECK (recipient_user_id = nullif(current_setting('app.user_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.drop_constraint("fk_requirements_active_question", "requirements", type_="foreignkey")
    for table in (
        "requirement_notifications",
        "ai_usage_events",
        "requirement_comments",
        "requirement_attachments",
        "requirement_tags",
        "requirement_summaries",
        "requirement_turns",
        "requirements",
    ):
        op.execute(f'DROP POLICY IF EXISTS "{table}_read" ON "{table}"')
        op.execute(f'DROP POLICY IF EXISTS "{table}_write" ON "{table}"')
        op.execute(f'DROP POLICY IF EXISTS "{table}_org" ON "{table}"')
        op.execute(f'DROP POLICY IF EXISTS "{table}_update" ON "{table}"')
        if table == "requirements":
            op.execute('DROP POLICY IF EXISTS "requirements_expert_update" ON "requirements"')
            op.execute('DROP POLICY IF EXISTS "requirements_org_write" ON "requirements"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    op.drop_table("requirement_notifications")
    op.drop_index("ix_ai_usage_events_requirement_id", table_name="ai_usage_events")
    op.drop_index("ix_ai_usage_events_org_id", table_name="ai_usage_events")
    op.drop_index("ix_ai_usage_org_created", table_name="ai_usage_events")
    op.drop_table("ai_usage_events")
    op.drop_table("requirement_comments")
    op.drop_index("ix_requirement_attachments_requirement", table_name="requirement_attachments")
    op.drop_table("requirement_attachments")
    op.drop_index("ix_requirement_tags_requirement", table_name="requirement_tags")
    op.drop_table("requirement_tags")
    op.drop_table("requirement_summaries")
    op.drop_index("ix_requirement_turns_requirement_order", table_name="requirement_turns")
    op.drop_table("requirement_turns")
    op.drop_index("uq_requirements_org_idempotency", table_name="requirements")
    op.drop_index("ix_requirements_assignee_status", table_name="requirements")
    op.drop_index("ix_requirements_org_status_updated", table_name="requirements")
    op.drop_table("requirements")
