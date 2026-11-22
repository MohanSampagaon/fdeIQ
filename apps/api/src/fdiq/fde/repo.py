from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.fde.schemas import FDEProfileUpdate, VerificationTrack
from fdiq.models import (
    FDEProfile,
    FDEProfileDomain,
    FDEProfileProduct,
    FDEProfileSkill,
    FDEProject,
    FDEVerification,
    FDEVerificationPublicStatus,
    TaxonomyNode,
)


class FDERepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_profile(self, user_id: UUID) -> FDEProfile | None:
        return await self._session.scalar(select(FDEProfile).where(FDEProfile.user_id == user_id))

    async def get_or_create_profile(self, user_id: UUID, display_name: str) -> FDEProfile:
        profile = await self.get_profile(user_id)
        if profile is not None:
            return profile
        profile = FDEProfile(
            user_id=user_id,
            display_name=display_name,
            version=1,
            status="draft",
            completeness=0,
            is_synthetic=False,
        )
        self._session.add(profile)
        await self._session.flush()
        return profile

    async def get_taxonomy_nodes(self, node_ids: set[UUID]) -> list[TaxonomyNode]:
        if not node_ids:
            return []
        result = await self._session.scalars(
            select(TaxonomyNode).where(
                TaxonomyNode.id.in_(node_ids), TaxonomyNode.is_active.is_(True)
            )
        )
        return list(result)

    async def create_or_update_profile(
        self,
        user_id: UUID,
        display_name: str,
        body: FDEProfileUpdate,
        *,
        completeness: int,
        search_text: str,
        expected_version: int | None,
    ) -> FDEProfile:
        profile = await self.get_profile(user_id)
        if profile is None:
            if expected_version is not None:
                raise ProfileVersionConflict
            profile = FDEProfile(
                user_id=user_id,
                display_name=display_name,
                version=0,
                status="draft",
                completeness=0,
                is_synthetic=False,
            )
            self._session.add(profile)
            profile.version = 0
        elif profile.version != expected_version:
            raise ProfileVersionConflict
        else:
            result = await self._session.execute(
                update(FDEProfile)
                .where(FDEProfile.id == profile.id, FDEProfile.version == expected_version)
                .values(
                    version=FDEProfile.version + 1,
                    status="draft",
                    published_at=None,
                )
            )
            if result.rowcount != 1:
                raise ProfileVersionConflict
            await self._session.refresh(profile)
        profile.display_name = display_name
        profile.headline = body.headline.strip()
        profile.bio = body.bio.strip()
        profile.location = body.location.strip()
        profile.region = body.region.strip()
        profile.timezone = body.timezone
        profile.languages = _normalize_strings(body.languages)
        profile.availability = body.availability
        profile.capacity_hours = body.capacity_hours
        profile.engagement_preferences = _normalize_strings(body.engagement_preferences)
        profile.status = "draft"
        profile.completeness = completeness
        profile.search_text = search_text
        if expected_version is None:
            profile.version = 1
        profile.published_at = None
        await self._session.flush()
        await self._session.execute(
            delete(FDEProfileSkill).where(FDEProfileSkill.profile_id == profile.id)
        )
        await self._session.execute(
            delete(FDEProfileDomain).where(FDEProfileDomain.profile_id == profile.id)
        )
        await self._session.execute(
            delete(FDEProfileProduct).where(FDEProfileProduct.profile_id == profile.id)
        )
        await self._session.execute(delete(FDEProject).where(FDEProject.profile_id == profile.id))
        self._session.add_all(
            [
                FDEProfileSkill(
                    profile_id=profile.id,
                    taxonomy_id=skill.taxonomy_id,
                    proficiency=skill.proficiency,
                    evidence=skill.evidence.strip(),
                )
                for skill in body.skills
            ]
        )
        self._session.add_all(
            [
                FDEProfileDomain(profile_id=profile.id, taxonomy_id=node_id)
                for node_id in body.domains
            ]
        )
        self._session.add_all(
            [
                FDEProfileProduct(profile_id=profile.id, taxonomy_id=node_id)
                for node_id in body.products
            ]
        )
        self._session.add_all(
            [
                FDEProject(
                    profile_id=profile.id,
                    title=project.title.strip(),
                    summary=project.summary.strip(),
                    role=project.role.strip(),
                    technologies=_normalize_strings(project.technologies),
                )
                for project in body.projects
            ]
        )
        await self._session.flush()
        return profile

    async def profile_skills(self, profile_id: UUID) -> list[tuple[FDEProfileSkill, TaxonomyNode]]:
        result = await self._session.execute(
            select(FDEProfileSkill, TaxonomyNode)
            .join(TaxonomyNode, TaxonomyNode.id == FDEProfileSkill.taxonomy_id)
            .where(FDEProfileSkill.profile_id == profile_id)
            .order_by(TaxonomyNode.name)
        )
        return list(result.tuples())

    async def profile_domains(self, profile_id: UUID) -> list[TaxonomyNode]:
        result = await self._session.scalars(
            select(TaxonomyNode)
            .join(FDEProfileDomain, FDEProfileDomain.taxonomy_id == TaxonomyNode.id)
            .where(FDEProfileDomain.profile_id == profile_id)
            .order_by(TaxonomyNode.name)
        )
        return list(result)

    async def profile_products(self, profile_id: UUID) -> list[TaxonomyNode]:
        result = await self._session.scalars(
            select(TaxonomyNode)
            .join(FDEProfileProduct, FDEProfileProduct.taxonomy_id == TaxonomyNode.id)
            .where(FDEProfileProduct.profile_id == profile_id)
            .order_by(TaxonomyNode.name)
        )
        return list(result)

    async def profile_projects(self, profile_id: UUID) -> list[FDEProject]:
        result = await self._session.scalars(
            select(FDEProject).where(FDEProject.profile_id == profile_id).order_by(FDEProject.id)
        )
        return list(result)

    async def publish(self, profile: FDEProfile, expected_version: int) -> None:
        published_at = datetime.now(UTC)
        result = await self._session.execute(
            update(FDEProfile)
            .where(FDEProfile.id == profile.id, FDEProfile.version == expected_version)
            .values(
                status="published",
                published_at=published_at,
                version=FDEProfile.version + 1,
            )
        )
        if result.rowcount != 1:
            raise ProfileVersionConflict
        await self._session.refresh(profile)
        await self._session.flush()

    async def verification_records(self, user_id: UUID) -> list[FDEVerification]:
        result = await self._session.scalars(
            select(FDEVerification)
            .where(FDEVerification.user_id == user_id)
            .order_by(FDEVerification.track)
        )
        return list(result)

    async def get_verification(
        self, user_id: UUID, track: VerificationTrack
    ) -> FDEVerification | None:
        return await self._session.scalar(
            select(FDEVerification).where(
                FDEVerification.user_id == user_id,
                FDEVerification.track == track,
            )
        )

    async def save_evidence(
        self,
        user_id: UUID,
        track: VerificationTrack,
        *,
        key: str,
        filename: str,
        content_type: str,
        sha256: str,
    ) -> FDEVerification:
        verification = await self.get_verification(user_id, track)
        if verification is None:
            verification = FDEVerification(user_id=user_id, track=track, status="pending")
            self._session.add(verification)
        verification.status = "pending"
        verification.evidence_key = key
        verification.evidence_filename = filename
        verification.evidence_content_type = content_type
        verification.evidence_sha256 = sha256
        verification.submitted_at = datetime.now(UTC)
        verification.reviewer_user_id = None
        verification.review_notes = None
        verification.reviewed_at = None
        verification.expires_at = None
        await self._save_public_status(verification)
        await self._session.flush()
        return verification

    async def list_verification_queue(self) -> list[tuple[FDEVerification, str, str]]:
        result = await self._session.execute(
            select(FDEVerification, FDEProfile.display_name, FDEProfile.headline)
            .join(FDEProfile, FDEProfile.user_id == FDEVerification.user_id)
            .where(FDEVerification.status == "pending")
            .order_by(FDEVerification.submitted_at, FDEVerification.id)
        )
        return list(result.tuples())

    async def review_verification(
        self,
        user_id: UUID,
        track: VerificationTrack,
        reviewer_id: UUID,
        status: str,
        notes: str,
        expires_at: datetime | None,
    ) -> FDEVerification | None:
        verification = await self.get_verification(user_id, track)
        if verification is None:
            return None
        verification.status = status
        verification.reviewer_user_id = reviewer_id
        verification.review_notes = notes.strip() or None
        verification.reviewed_at = datetime.now(UTC)
        verification.expires_at = expires_at if status == "verified" else None
        await self._save_public_status(verification)
        await self._session.flush()
        return verification

    async def public_statuses(
        self, user_ids: list[UUID], track: VerificationTrack | None = "identity"
    ) -> dict[tuple[UUID, str], FDEVerificationPublicStatus]:
        if not user_ids:
            return {}
        statement = select(FDEVerificationPublicStatus).where(
            FDEVerificationPublicStatus.user_id.in_(user_ids)
        )
        if track is not None:
            statement = statement.where(FDEVerificationPublicStatus.track == track)
        result = await self._session.scalars(statement)
        return {(entry.user_id, entry.track): entry for entry in result}

    async def profile_is_public(self, user_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(FDEProfile.id).where(
                    FDEProfile.user_id == user_id,
                    or_(FDEProfile.status == "published", FDEProfile.is_synthetic.is_(True)),
                )
            )
        )

    async def save_seed_verification(
        self,
        user_id: UUID,
        track: VerificationTrack,
        status: str,
        expires_at: datetime | None,
    ) -> None:
        verification = await self.get_verification(user_id, track)
        if verification is None:
            verification = FDEVerification(user_id=user_id, track=track, status=status)
            self._session.add(verification)
        verification.status = status
        verification.expires_at = expires_at
        verification.is_synthetic = True
        await self._save_public_status(verification)

    async def list_facets(
        self,
    ) -> tuple[list[TaxonomyNode], list[TaxonomyNode], list[TaxonomyNode], list[str], list[str]]:
        nodes = await self._session.scalars(
            select(TaxonomyNode)
            .where(TaxonomyNode.is_active.is_(True))
            .order_by(TaxonomyNode.kind, TaxonomyNode.name)
        )
        active = list(nodes)
        regions = await self._session.scalars(
            select(FDEProfile.region)
            .where(FDEProfile.status == "published", FDEProfile.region != "")
            .distinct()
            .order_by(FDEProfile.region)
        )
        timezones = await self._session.scalars(
            select(FDEProfile.timezone)
            .where(FDEProfile.status == "published")
            .distinct()
            .order_by(FDEProfile.timezone)
        )
        return (
            [node for node in active if node.kind == "skill"],
            [node for node in active if node.kind == "domain"],
            [node for node in active if node.kind == "product"],
            list(regions),
            list(timezones),
        )

    async def discover(
        self,
        *,
        query: str | None,
        skill_ids: list[UUID],
        domain_ids: list[UUID],
        product_ids: list[UUID],
        availability: str | None,
        region: str | None,
        timezone: str | None,
        verified_only: bool,
        sort: str,
        limit: int,
        cursor: tuple[float, datetime, UUID] | None,
    ) -> tuple[list[tuple[FDEProfile, float]], int]:
        conditions = [FDEProfile.status == "published"]
        if query:
            ts_query = func.websearch_to_tsquery("simple", query)
            conditions.append(FDEProfile.search_vector.op("@@")(ts_query))
        if skill_ids:
            conditions.append(
                select(FDEProfileSkill.profile_id)
                .where(
                    FDEProfileSkill.profile_id == FDEProfile.id,
                    FDEProfileSkill.taxonomy_id.in_(skill_ids),
                )
                .exists()
            )
        if domain_ids:
            conditions.append(
                select(FDEProfileDomain.profile_id)
                .where(
                    FDEProfileDomain.profile_id == FDEProfile.id,
                    FDEProfileDomain.taxonomy_id.in_(domain_ids),
                )
                .exists()
            )
        if product_ids:
            conditions.append(
                select(FDEProfileProduct.profile_id)
                .where(
                    FDEProfileProduct.profile_id == FDEProfile.id,
                    FDEProfileProduct.taxonomy_id.in_(product_ids),
                )
                .exists()
            )
        if availability:
            conditions.append(FDEProfile.availability == availability)
        if region:
            conditions.append(FDEProfile.region == region)
        if timezone:
            conditions.append(FDEProfile.timezone == timezone)
        if verified_only:
            conditions.append(
                select(FDEVerificationPublicStatus.user_id)
                .where(
                    FDEVerificationPublicStatus.user_id == FDEProfile.user_id,
                    FDEVerificationPublicStatus.track == "identity",
                    FDEVerificationPublicStatus.status == "verified",
                    or_(
                        FDEVerificationPublicStatus.expires_at.is_(None),
                        FDEVerificationPublicStatus.expires_at > func.now(),
                    ),
                )
                .exists()
            )

        rank: Any = (
            func.ts_rank(
                FDEProfile.search_vector,
                func.websearch_to_tsquery("simple", query),
            )
            if query
            else literal(0.0)
        )
        total_conditions = list(conditions)
        if cursor is not None:
            cursor_rank, cursor_published_at, cursor_id = cursor
            if sort == "completeness":
                conditions.append(
                    or_(
                        FDEProfile.completeness < int(cursor_rank),
                        and_(
                            FDEProfile.completeness == int(cursor_rank),
                            FDEProfile.published_at < cursor_published_at,
                        ),
                        and_(
                            FDEProfile.completeness == int(cursor_rank),
                            FDEProfile.published_at == cursor_published_at,
                            FDEProfile.id < cursor_id,
                        ),
                    )
                )
            elif sort == "recent":
                conditions.append(
                    or_(
                        FDEProfile.published_at < cursor_published_at,
                        and_(
                            FDEProfile.published_at == cursor_published_at,
                            FDEProfile.id < cursor_id,
                        ),
                    )
                )
            else:
                conditions.append(
                    or_(
                        rank < cursor_rank,
                        and_(rank == cursor_rank, FDEProfile.published_at < cursor_published_at),
                        and_(
                            rank == cursor_rank,
                            FDEProfile.published_at == cursor_published_at,
                            FDEProfile.id < cursor_id,
                        ),
                    )
                )

        count_statement = select(func.count()).select_from(FDEProfile).where(*total_conditions)
        total = await self._session.scalar(count_statement)
        rank_column = rank.label("rank")
        statement = select(FDEProfile, rank_column).where(*conditions)
        if sort == "completeness":
            statement = statement.order_by(
                FDEProfile.completeness.desc(),
                FDEProfile.published_at.desc(),
                FDEProfile.id.desc(),
            )
        elif sort == "recent":
            statement = statement.order_by(FDEProfile.published_at.desc(), FDEProfile.id.desc())
        else:
            statement = statement.order_by(
                rank_column.desc(),
                FDEProfile.published_at.desc(),
                FDEProfile.id.desc(),
            )
        rows = await self._session.execute(statement.limit(limit + 1))
        return list(rows.tuples()), int(total or 0)

    async def discovery_details(
        self, profile_ids: list[UUID]
    ) -> tuple[
        dict[UUID, list[tuple[UUID, str, int]]],
        dict[UUID, list[str]],
        dict[UUID, list[str]],
        dict[UUID, list[tuple[str, str]]],
    ]:
        if not profile_ids:
            return {}, {}, {}, {}
        skill_rows = await self._session.execute(
            select(
                FDEProfileSkill.profile_id,
                TaxonomyNode.id,
                TaxonomyNode.name,
                FDEProfileSkill.proficiency,
            )
            .join(TaxonomyNode, TaxonomyNode.id == FDEProfileSkill.taxonomy_id)
            .where(FDEProfileSkill.profile_id.in_(profile_ids))
        )
        domain_rows = await self._session.execute(
            select(FDEProfileDomain.profile_id, TaxonomyNode.name)
            .join(TaxonomyNode, TaxonomyNode.id == FDEProfileDomain.taxonomy_id)
            .where(FDEProfileDomain.profile_id.in_(profile_ids))
        )
        product_rows = await self._session.execute(
            select(FDEProfileProduct.profile_id, TaxonomyNode.name)
            .join(TaxonomyNode, TaxonomyNode.id == FDEProfileProduct.taxonomy_id)
            .where(FDEProfileProduct.profile_id.in_(profile_ids))
        )
        project_rows = await self._session.execute(
            select(FDEProject.profile_id, FDEProject.title, FDEProject.summary)
            .where(FDEProject.profile_id.in_(profile_ids))
            .order_by(FDEProject.id)
        )
        skills: dict[UUID, list[tuple[UUID, str, int]]] = {}
        for profile_id, taxonomy_id, name, proficiency in skill_rows.tuples():
            skills.setdefault(profile_id, []).append((taxonomy_id, name, proficiency))
        domains: dict[UUID, list[str]] = {}
        for profile_id, name in domain_rows.tuples():
            domains.setdefault(profile_id, []).append(name)
        products: dict[UUID, list[str]] = {}
        for profile_id, name in product_rows.tuples():
            products.setdefault(profile_id, []).append(name)
        projects: dict[UUID, list[tuple[str, str]]] = {}
        for profile_id, title, summary in project_rows.tuples():
            projects.setdefault(profile_id, []).append((title, summary))
        return skills, domains, products, projects

    async def commit(self) -> None:
        await self._session.commit()

    async def _save_public_status(self, verification: FDEVerification) -> None:
        public = await self._session.get(
            FDEVerificationPublicStatus, (verification.user_id, verification.track)
        )
        if public is None:
            public = FDEVerificationPublicStatus(
                user_id=verification.user_id,
                track=verification.track,
                status=verification.status,
                expires_at=verification.expires_at,
            )
            self._session.add(public)
        else:
            public.status = verification.status
            public.expires_at = verification.expires_at


class ProfileVersionConflict(Exception):
    pass


def _normalize_strings(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))
