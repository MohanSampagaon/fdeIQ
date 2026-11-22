"""Add taxonomy, FDE profiles, verification, and discovery."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_phase_two"
down_revision = "0002_phase_one"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "taxonomy_nodes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("synonyms", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "kind IN ('skill', 'domain', 'product', 'role')", name="ck_taxonomy_nodes_kind"
        ),
    )
    op.create_index("ix_taxonomy_nodes_kind_parent", "taxonomy_nodes", ["kind", "parent_id"])
    op.create_table(
        "fde_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("display_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("headline", sa.String(200), nullable=False, server_default=""),
        sa.Column("bio", sa.Text(), nullable=False, server_default=""),
        sa.Column("location", sa.String(120), nullable=False, server_default=""),
        sa.Column("region", sa.String(80), nullable=False, server_default=""),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("languages", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("availability", sa.String(20), nullable=False, server_default="available"),
        sa.Column("capacity_hours", sa.Integer(), nullable=False, server_default="40"),
        sa.Column(
            "engagement_preferences", postgresql.JSONB(), nullable=False, server_default="[]"
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("completeness", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("search_text", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple', coalesce(search_text, ''))", persisted=True),
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "availability IN ('available', 'limited', 'unavailable')",
            name="ck_fde_profiles_availability",
        ),
        sa.CheckConstraint("capacity_hours BETWEEN 0 AND 60", name="ck_fde_profiles_capacity"),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_fde_profiles_status"),
        sa.CheckConstraint("completeness BETWEEN 0 AND 100", name="ck_fde_profiles_completeness"),
    )
    op.create_index("ix_fde_profiles_user_id", "fde_profiles", ["user_id"], unique=True)
    op.create_index("ix_fde_profiles_status_region", "fde_profiles", ["status", "region"])
    op.create_index(
        "ix_fde_profiles_status_availability", "fde_profiles", ["status", "availability"]
    )
    op.create_index(
        "ix_fde_profiles_search_vector",
        "fde_profiles",
        ["search_vector"],
        postgresql_using="gin",
    )
    for table in ("fde_profile_skills", "fde_profile_domains", "fde_profile_products"):
        op.create_table(
            table,
            sa.Column(
                "profile_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("fde_profiles.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "taxonomy_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("taxonomy_nodes.id", ondelete="RESTRICT"),
                primary_key=True,
            ),
            *(
                [
                    sa.Column("proficiency", sa.Integer(), nullable=False),
                    sa.Column("evidence", sa.Text(), nullable=False, server_default=""),
                    sa.CheckConstraint(
                        "proficiency BETWEEN 1 AND 5", name="ck_fde_profile_skills_proficiency"
                    ),
                ]
                if table == "fde_profile_skills"
                else []
            ),
        )
    op.create_table(
        "fde_projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("fde_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("summary", sa.String(1000), nullable=False),
        sa.Column("role", sa.String(120), nullable=False, server_default=""),
        sa.Column("technologies", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_fde_projects_profile_id", "fde_projects", ["profile_id"])
    op.create_table(
        "fde_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("track", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="not_started"),
        sa.Column("evidence_key", sa.String(500), nullable=True),
        sa.Column("evidence_filename", sa.String(255), nullable=True),
        sa.Column("evidence_content_type", sa.String(100), nullable=True),
        sa.Column("evidence_sha256", sa.String(64), nullable=True),
        sa.Column(
            "reviewer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "track", name="uq_fde_verifications_user_track"),
        sa.CheckConstraint(
            "track IN ('identity', 'skills_assessment', 'product_credential')",
            name="ck_fde_verifications_track",
        ),
        sa.CheckConstraint(
            "status IN ('not_started', 'pending', 'verified', 'rejected', 'expired')",
            name="ck_fde_verifications_status",
        ),
    )
    op.create_index("ix_fde_verifications_user_id", "fde_verifications", ["user_id"])
    op.create_index("ix_fde_verifications_status_track", "fde_verifications", ["status", "track"])
    op.create_table(
        "fde_verification_public_statuses",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("track", sa.String(32), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="not_started"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "track IN ('identity', 'skills_assessment', 'product_credential')",
            name="ck_fde_verification_public_track",
        ),
        sa.CheckConstraint(
            "status IN ('not_started', 'pending', 'verified', 'rejected', 'expired')",
            name="ck_fde_verification_public_status",
        ),
    )

    tables = (
        "taxonomy_nodes",
        "fde_profiles",
        "fde_profile_skills",
        "fde_profile_domains",
        "fde_profile_products",
        "fde_projects",
        "fde_verifications",
        "fde_verification_public_statuses",
    )
    for table in tables:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')

    op.execute(
        """
        CREATE POLICY taxonomy_read ON taxonomy_nodes FOR SELECT
        USING (is_active OR current_setting('app.is_platform_admin', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY taxonomy_admin_write ON taxonomy_nodes
        USING (current_setting('app.is_platform_admin', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        WITH CHECK (current_setting('app.is_platform_admin', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY fde_profiles_read ON fde_profiles FOR SELECT
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR status = 'published' OR is_synthetic
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY fde_profiles_owner_write ON fde_profiles
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.seed_mode', true) = 'true')
        WITH CHECK (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    for table, policy in (
        ("fde_profile_skills", "fde_profile_skills"),
        ("fde_profile_domains", "fde_profile_domains"),
        ("fde_profile_products", "fde_profile_products"),
        ("fde_projects", "fde_projects"),
    ):
        op.execute(
            f"""
            CREATE POLICY {policy}_read ON {table} FOR SELECT
            USING (EXISTS (
              SELECT 1 FROM fde_profiles p WHERE p.id = {table}.profile_id
                AND (p.user_id = nullif(current_setting('app.user_id', true), '')::uuid
                  OR p.status = 'published' OR p.is_synthetic
                  OR current_setting('app.seed_mode', true) = 'true')
            ))
            """
        )
        op.execute(
            f"""
            CREATE POLICY {policy}_owner_write ON {table}
            USING (EXISTS (
              SELECT 1 FROM fde_profiles p WHERE p.id = {table}.profile_id
                AND (p.user_id = nullif(current_setting('app.user_id', true), '')::uuid
                  OR current_setting('app.seed_mode', true) = 'true')
            ))
            WITH CHECK (EXISTS (
              SELECT 1 FROM fde_profiles p WHERE p.id = {table}.profile_id
                AND (p.user_id = nullif(current_setting('app.user_id', true), '')::uuid
                  OR current_setting('app.seed_mode', true) = 'true')
            ))
            """
        )
    op.execute(
        """
        CREATE POLICY fde_verifications_read ON fde_verifications FOR SELECT
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_expert', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY fde_verifications_write ON fde_verifications
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_expert', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        WITH CHECK (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_expert', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY verification_status_public_read ON fde_verification_public_statuses
        FOR SELECT USING (true)
        """
    )
    op.execute(
        """
        CREATE POLICY verification_status_write ON fde_verification_public_statuses
        USING (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_expert', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        WITH CHECK (user_id = nullif(current_setting('app.user_id', true), '')::uuid
          OR current_setting('app.is_platform_expert', true) = 'true'
          OR current_setting('app.seed_mode', true) = 'true')
        """
    )
    op.execute(
        """
        CREATE POLICY users_synthetic_seed ON users
        USING (
          is_synthetic AND current_setting('app.seed_mode', true) = 'true'
        )
        WITH CHECK (is_synthetic AND current_setting('app.seed_mode', true) = 'true')
        """
    )


def downgrade() -> None:
    for table, policy in (
        ("fde_verifications", "fde_verifications_write"),
        ("fde_verifications", "fde_verifications_read"),
        ("fde_verification_public_statuses", "verification_status_write"),
        ("fde_verification_public_statuses", "verification_status_public_read"),
        ("fde_projects", "fde_projects_owner_write"),
        ("fde_projects", "fde_projects_read"),
        ("fde_profile_products", "fde_profile_products_owner_write"),
        ("fde_profile_products", "fde_profile_products_read"),
        ("fde_profile_domains", "fde_profile_domains_owner_write"),
        ("fde_profile_domains", "fde_profile_domains_read"),
        ("fde_profile_skills", "fde_profile_skills_owner_write"),
        ("fde_profile_skills", "fde_profile_skills_read"),
        ("fde_profiles", "fde_profiles_owner_write"),
        ("fde_profiles", "fde_profiles_read"),
        ("taxonomy_nodes", "taxonomy_admin_write"),
        ("taxonomy_nodes", "taxonomy_read"),
    ):
        op.execute(f'DROP POLICY "{policy}" ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')

    op.execute('DROP POLICY "users_synthetic_seed" ON "users"')
    op.drop_table("fde_verification_public_statuses")
    op.drop_index("ix_fde_verifications_status_track", table_name="fde_verifications")
    op.drop_index("ix_fde_verifications_user_id", table_name="fde_verifications")
    op.drop_table("fde_verifications")
    op.drop_index("ix_fde_projects_profile_id", table_name="fde_projects")
    op.drop_table("fde_projects")
    op.drop_table("fde_profile_products")
    op.drop_table("fde_profile_domains")
    op.drop_table("fde_profile_skills")
    op.drop_index("ix_fde_profiles_search_vector", table_name="fde_profiles")
    op.drop_index("ix_fde_profiles_status_availability", table_name="fde_profiles")
    op.drop_index("ix_fde_profiles_status_region", table_name="fde_profiles")
    op.drop_index("ix_fde_profiles_user_id", table_name="fde_profiles")
    op.drop_table("fde_profiles")
    op.drop_index("ix_taxonomy_nodes_kind_parent", table_name="taxonomy_nodes")
    op.drop_table("taxonomy_nodes")
    op.drop_column("users", "is_synthetic")
