from __future__ import annotations

import base64
import binascii
import hashlib
import re
from datetime import UTC, datetime, timedelta
from pathlib import PurePath
from typing import Literal, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from fdiq.audit import service as audit_service
from fdiq.audit.repo import AuditRepo
from fdiq.errors import Conflict, Forbidden, InvalidOperation, NotFound
from fdiq.fde.repo import FDERepo, ProfileVersionConflict
from fdiq.fde.schemas import (
    Availability,
    DiscoveryFacets,
    DiscoveryPage,
    DiscoveryProfileRead,
    FDEProfileRead,
    FDEProfileUpdate,
    FDEProjectRead,
    ProfileSkillRead,
    PublicProjectRead,
    PublicSkillRead,
    VerificationQueueItemRead,
    VerificationReview,
    VerificationStatus,
    VerificationStatusRead,
    VerificationTrack,
)
from fdiq.identity.policy import Actor
from fdiq.models import FDEProfile, FDEVerification, TaxonomyNode
from fdiq.providers import StorageProvider
from fdiq.taxonomy.schemas import TaxonomyNodeRead

ALLOWED_EVIDENCE_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png", "text/plain"})
MAX_EVIDENCE_SIZE = 10 * 1024 * 1024
TRACKS: tuple[VerificationTrack, ...] = ("identity", "skills_assessment", "product_credential")
DISCOVERY_SORTS = frozenset({"relevance", "recent", "completeness"})
REGION_PATTERN = re.compile(r"^[\w][\w .,'-]{1,78}$", re.UNICODE)


class FDEService:
    def __init__(
        self,
        repository: FDERepo,
        audit_repository: AuditRepo,
        storage: StorageProvider,
    ) -> None:
        self._repo = repository
        self._audit = audit_repository
        self._storage = storage

    async def get_profile(self, actor: Actor) -> FDEProfileRead:
        profile = await self._repo.get_or_create_profile(actor.id, actor.display_name)
        await self._repo.commit()
        return await self._profile_read(profile)

    async def update_profile(
        self, actor: Actor, body: FDEProfileUpdate, expected_version: int, request_id: str
    ) -> FDEProfileRead:
        taxonomy = await self._validate_taxonomy(body)
        try:
            ZoneInfo(body.timezone)
        except ZoneInfoNotFoundError as exc:
            raise InvalidOperation("The timezone must be a recognized IANA timezone.") from exc
        if not REGION_PATTERN.fullmatch(body.region.strip()):
            raise InvalidOperation("The region contains unsupported characters.")

        completeness = profile_completeness(body)
        search_text = _search_text(body, taxonomy)
        current = await self._repo.get_profile(actor.id)
        before = (
            {"status": current.status, "completeness": current.completeness}
            if current is not None
            else None
        )
        try:
            profile = await self._repo.create_or_update_profile(
                actor.id,
                actor.display_name,
                body,
                completeness=completeness,
                search_text=search_text,
                expected_version=expected_version,
            )
        except ProfileVersionConflict as exc:
            raise Conflict("The profile changed; reload it before saving.") from exc
        await audit_service.record_change(
            self._audit,
            org_id=None,
            actor_user_id=actor.id,
            action="fde.profile_saved",
            entity_type="fde_profile",
            entity_id=str(profile.id),
            before=before,
            after={"status": profile.status, "completeness": profile.completeness},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._profile_read(profile)

    async def publish_profile(
        self, actor: Actor, request_id: str, expected_version: int
    ) -> FDEProfileRead:
        profile = await self._repo.get_profile(actor.id)
        if profile is None:
            raise NotFound("Save a profile before publishing it.")
        if profile.completeness < 70:
            raise InvalidOperation("Complete at least 70% of the profile before publishing.")
        previous_status = profile.status
        try:
            await self._repo.publish(profile, expected_version)
        except ProfileVersionConflict as exc:
            raise Conflict("The profile changed; reload it before publishing.") from exc
        await audit_service.record_change(
            self._audit,
            org_id=None,
            actor_user_id=actor.id,
            action="fde.profile_published",
            entity_type="fde_profile",
            entity_id=str(profile.id),
            before={"status": previous_status},
            after={"status": profile.status, "completeness": profile.completeness},
            request_id=request_id,
        )
        await self._repo.commit()
        return await self._profile_read(profile)

    async def verification_statuses(self, actor: Actor) -> list[VerificationStatusRead]:
        existing = {item.track: item for item in await self._repo.verification_records(actor.id)}
        now = datetime.now(UTC)
        return [
            VerificationStatusRead(
                track=track,
                status=_effective_status(existing[track], now)
                if track in existing
                else "not_started",
                expires_at=existing[track].expires_at if track in existing else None,
            )
            for track in TRACKS
        ]

    async def submit_evidence(
        self,
        actor: Actor,
        track: VerificationTrack,
        filename: str,
        content_type: str,
        data: bytes,
        request_id: str,
    ) -> VerificationStatusRead:
        if not data or len(data) > MAX_EVIDENCE_SIZE:
            raise InvalidOperation("Evidence must be a non-empty file no larger than 10 MB.")
        if content_type not in ALLOWED_EVIDENCE_TYPES:
            raise InvalidOperation("Evidence must be a PDF, PNG, JPEG, or plain-text file.")
        safe_filename = _safe_filename(filename)
        previous = await self._repo.get_verification(actor.id, track)
        old_key = previous.evidence_key if previous else None
        key = f"fde-verifications/{actor.id}/{track}/{uuid4()}"
        sha256 = hashlib.sha256(data).hexdigest()
        await self._storage.upload(key, data, content_type)
        try:
            entry = await self._repo.save_evidence(
                actor.id,
                track,
                key=key,
                filename=safe_filename,
                content_type=content_type,
                sha256=sha256,
            )
            await audit_service.record_change(
                self._audit,
                org_id=None,
                actor_user_id=actor.id,
                action="fde.verification_submitted",
                entity_type="fde_verification",
                entity_id=str(entry.id),
                before={"status": previous.status if previous else "not_started"},
                after={"track": track, "status": "pending"},
                request_id=request_id,
            )
            await self._repo.commit()
        except SQLAlchemyError:
            await self._storage.delete(key)
            raise
        if old_key is not None:
            await self._storage.delete(old_key)
        return VerificationStatusRead(track=track, status="pending", expires_at=None)

    async def verification_queue(self) -> list[VerificationQueueItemRead]:
        now = datetime.now(UTC)
        rows = await self._repo.list_verification_queue()
        return [
            VerificationQueueItemRead(
                user_id=entry.user_id,
                display_name=display_name,
                headline=headline,
                track=entry.track,  # type: ignore[arg-type]
                status=_effective_status(entry, now),
                expires_at=entry.expires_at,
                evidence_available=entry.evidence_key is not None,
                evidence_filename=entry.evidence_filename,
                submitted_at=entry.submitted_at,
                review_notes=entry.review_notes,
            )
            for entry, display_name, headline in rows
        ]

    async def download_evidence(
        self, actor: Actor, user_id: UUID, track: VerificationTrack
    ) -> tuple[bytes, str, str]:
        entry = await self._repo.get_verification(user_id, track)
        if entry is None or entry.evidence_key is None:
            raise NotFound("Verification evidence is not available.")
        if actor.id != user_id and not ({"expert", "admin"} & actor.roles):
            raise Forbidden("Verification evidence is restricted to the FDE and reviewers.")
        return (
            await self._storage.download(entry.evidence_key),
            entry.evidence_content_type or "application/octet-stream",
            entry.evidence_filename or "evidence",
        )

    async def review_verification(
        self,
        actor: Actor,
        user_id: UUID,
        track: VerificationTrack,
        body: VerificationReview,
        request_id: str,
    ) -> VerificationStatusRead:
        current = await self._repo.get_verification(user_id, track)
        if current is None or current.status != "pending":
            raise Conflict("Only pending verifications can be reviewed.")
        expires_at = body.expires_at
        if body.status == "verified":
            expires_at = expires_at or datetime.now(UTC) + timedelta(days=365)
            if expires_at <= datetime.now(UTC):
                raise InvalidOperation("A verified credential must expire in the future.")
        entry = await self._repo.review_verification(
            user_id,
            track,
            actor.id,
            body.status,
            body.review_notes,
            expires_at,
        )
        if entry is None:
            raise NotFound("The verification record does not exist.")
        await audit_service.record_change(
            self._audit,
            org_id=None,
            actor_user_id=actor.id,
            action=f"fde.verification_{body.status}",
            entity_type="fde_verification",
            entity_id=str(entry.id),
            before={"status": current.status},
            after={"track": track, "status": entry.status},
            request_id=request_id,
        )
        await self._repo.commit()
        return VerificationStatusRead(
            track=track,
            status=entry.status,  # type: ignore[arg-type]
            expires_at=entry.expires_at,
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
        cursor_token: str | None,
    ) -> DiscoveryPage:
        if sort not in DISCOVERY_SORTS:
            raise InvalidOperation("Sort must be relevance, recent, or completeness.")
        if (
            len(set(skill_ids)) != len(skill_ids)
            or len(set(domain_ids)) != len(domain_ids)
            or len(set(product_ids)) != len(product_ids)
        ):
            raise InvalidOperation("Duplicate taxonomy filters are not allowed.")
        cursor = _decode_cursor(cursor_token, sort) if cursor_token else None
        rows, total = await self._repo.discover(
            query=query.strip() if query and query.strip() else None,
            skill_ids=skill_ids,
            domain_ids=domain_ids,
            product_ids=product_ids,
            availability=availability,
            region=region,
            timezone=timezone,
            verified_only=verified_only,
            sort=sort,
            limit=limit,
            cursor=cursor,
        )
        more = len(rows) > limit
        page_rows = rows[:limit]
        profile_ids = [profile.id for profile, _ in page_rows]
        skills, domains, products, projects = await self._repo.discovery_details(profile_ids)
        statuses = await self._repo.public_statuses([profile.user_id for profile, _ in page_rows])
        now = datetime.now(UTC)
        items: list[DiscoveryProfileRead] = []
        for profile, _rank in page_rows:
            status = statuses.get((profile.user_id, "identity"))
            identity_status = (
                _status_value(status.status, status.expires_at, now)
                if status is not None
                else "not_started"
            )
            items.append(
                DiscoveryProfileRead(
                    user_id=profile.user_id,
                    display_name=profile.display_name,
                    headline=profile.headline,
                    bio=profile.bio,
                    location=profile.location,
                    region=profile.region,
                    timezone=profile.timezone,
                    languages=profile.languages,
                    availability=cast(Availability, profile.availability),
                    capacity_hours=profile.capacity_hours,
                    domains=domains.get(profile.id, []),
                    products=products.get(profile.id, []),
                    skills=[
                        PublicSkillRead(id=taxonomy_id, name=name, proficiency=proficiency)
                        for taxonomy_id, name, proficiency in skills.get(profile.id, [])
                    ],
                    projects=[
                        PublicProjectRead(title=title, summary=summary)
                        for title, summary in projects.get(profile.id, [])
                    ],
                    identity_status=identity_status,
                    is_synthetic=profile.is_synthetic,
                    completeness=profile.completeness,
                )
            )
        next_cursor = _encode_cursor(page_rows[-1], sort) if more and page_rows else None
        return DiscoveryPage(items=items, next_cursor=next_cursor, total=total)

    async def facets(self) -> DiscoveryFacets:
        skills, domains, products, regions, timezones = await self._repo.list_facets()
        return DiscoveryFacets(
            skills=[TaxonomyNodeRead.model_validate(node, from_attributes=True) for node in skills],
            domains=[
                TaxonomyNodeRead.model_validate(node, from_attributes=True) for node in domains
            ],
            products=[
                TaxonomyNodeRead.model_validate(node, from_attributes=True) for node in products
            ],
            regions=regions,
            timezones=timezones,
        )

    async def public_verification_statuses(self, user_id: UUID) -> list[VerificationStatusRead]:
        if not await self._repo.profile_is_public(user_id):
            raise NotFound("The published profile does not exist.")
        statuses = await self._repo.public_statuses([user_id], track=None)
        now = datetime.now(UTC)
        result: list[VerificationStatusRead] = []
        for track in TRACKS:
            entry = statuses.get((user_id, track))
            result.append(
                VerificationStatusRead(
                    track=track,
                    status=_status_value(entry.status, entry.expires_at, now)
                    if entry is not None
                    else "not_started",
                    expires_at=entry.expires_at if entry is not None else None,
                )
            )
        return result

    async def _validate_taxonomy(self, body: FDEProfileUpdate) -> dict[UUID, TaxonomyNode]:
        skill_ids = [skill.taxonomy_id for skill in body.skills]
        all_ids = set(skill_ids + body.domains + body.products)
        if (
            len(set(skill_ids)) != len(skill_ids)
            or len(set(body.domains)) != len(body.domains)
            or len(set(body.products)) != len(body.products)
        ):
            raise InvalidOperation("A taxonomy selection cannot be repeated.")
        nodes = await self._repo.get_taxonomy_nodes(all_ids)
        by_id = {node.id: node for node in nodes}
        if len(by_id) != len(all_ids):
            raise InvalidOperation("Every selected taxonomy item must be active.")
        for node_id in skill_ids:
            if by_id[node_id].kind != "skill":
                raise InvalidOperation("Profile skills must use skill taxonomy nodes.")
        for node_id in body.domains:
            if by_id[node_id].kind != "domain":
                raise InvalidOperation("Profile domains must use domain taxonomy nodes.")
        for node_id in body.products:
            if by_id[node_id].kind != "product":
                raise InvalidOperation("Profile products must use product taxonomy nodes.")
        return by_id

    async def _profile_read(self, profile: FDEProfile) -> FDEProfileRead:
        skill_rows = await self._repo.profile_skills(profile.id)
        domains = await self._repo.profile_domains(profile.id)
        products = await self._repo.profile_products(profile.id)
        projects = await self._repo.profile_projects(profile.id)
        return FDEProfileRead(
            id=profile.id,
            user_id=profile.user_id,
            display_name=profile.display_name,
            headline=profile.headline,
            bio=profile.bio,
            location=profile.location,
            region=profile.region,
            timezone=profile.timezone,
            languages=profile.languages,
            availability=cast(Availability, profile.availability),
            capacity_hours=profile.capacity_hours,
            engagement_preferences=profile.engagement_preferences,
            status=cast(Literal["draft", "published"], profile.status),
            completeness=profile.completeness,
            version=profile.version,
            skills=[
                ProfileSkillRead(
                    taxonomy_id=skill.taxonomy_id,
                    proficiency=skill.proficiency,
                    evidence=skill.evidence,
                    name=node.name,
                )
                for skill, node in skill_rows
            ],
            domains=[
                TaxonomyNodeRead.model_validate(node, from_attributes=True) for node in domains
            ],
            products=[
                TaxonomyNodeRead.model_validate(node, from_attributes=True) for node in products
            ],
            projects=[
                FDEProjectRead.model_validate(project, from_attributes=True) for project in projects
            ],
        )


def profile_completeness(body: FDEProfileUpdate) -> int:
    score = 0
    score += 10 if body.headline.strip() else 0
    score += 15 if len(body.bio.strip()) >= 80 else 8 if body.bio.strip() else 0
    score += 10 if body.location.strip() and body.region.strip() else 0
    score += 5 if body.timezone.strip() else 0
    score += 10 if body.languages else 0
    score += 20 if len(body.skills) >= 3 else min(20, len(body.skills) * 6)
    score += 10 if body.products else 0
    score += 15 if body.projects else 0
    score += 5 if body.capacity_hours and body.engagement_preferences else 0
    return min(score, 100)


def _search_text(body: FDEProfileUpdate, taxonomy: dict[UUID, TaxonomyNode]) -> str:
    values = [
        body.headline,
        body.bio,
        body.location,
        body.region,
        body.timezone,
        *body.languages,
        *body.engagement_preferences,
        *[taxonomy[skill.taxonomy_id].name for skill in body.skills],
        *[synonym for skill in body.skills for synonym in taxonomy[skill.taxonomy_id].synonyms],
        *[taxonomy[node_id].name for node_id in body.domains],
        *[synonym for node_id in body.domains for synonym in taxonomy[node_id].synonyms],
        *[taxonomy[node_id].name for node_id in body.products],
        *[synonym for node_id in body.products for synonym in taxonomy[node_id].synonyms],
    ]
    for project in body.projects:
        values.extend((project.title, project.summary, project.role, *project.technologies))
    return " ".join(value.strip() for value in values if value.strip())


def _effective_status(verification: FDEVerification, now: datetime) -> VerificationStatus:
    return _status_value(verification.status, verification.expires_at, now)


def _status_value(status: str, expires_at: datetime | None, now: datetime) -> VerificationStatus:
    if status == "verified" and expires_at is not None and expires_at <= now:
        return "expired"
    status_by_name: dict[str, VerificationStatus] = {
        "not_started": "not_started",
        "pending": "pending",
        "verified": "verified",
        "rejected": "rejected",
        "expired": "expired",
    }
    if status not in status_by_name:
        raise RuntimeError(f"Unknown verification status stored: {status}")
    return status_by_name[status]


def _safe_filename(value: str) -> str:
    filename = PurePath(value.replace("\\", "/")).name
    clean = "".join(character for character in filename if character.isprintable()).strip(" .")
    if not clean:
        raise InvalidOperation("A valid evidence filename is required.")
    return clean[:255]


class DiscoveryCursor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sort: str
    value: float
    published_at: datetime
    id: UUID


def _encode_cursor(row: tuple[FDEProfile, float], sort: str) -> str:
    profile, rank = row
    sort_value = (
        profile.completeness if sort == "completeness" else rank if sort == "relevance" else 0
    )
    if profile.published_at is None:
        raise RuntimeError("Published profiles must have a publication timestamp.")
    payload = (
        DiscoveryCursor(
            sort=sort,
            value=sort_value,
            published_at=profile.published_at,
            id=profile.id,
        )
        .model_dump_json()
        .encode()
    )
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def _decode_cursor(cursor: str, expected_sort: str) -> tuple[float, datetime, UUID]:
    try:
        padding = "=" * (-len(cursor) % 4)
        payload = DiscoveryCursor.model_validate_json(base64.urlsafe_b64decode(cursor + padding))
        if payload.sort != expected_sort:
            raise ValueError
        return payload.value, payload.published_at, payload.id
    except (ValueError, TypeError, binascii.Error, ValidationError) as exc:
        raise InvalidOperation(
            "The discovery cursor is invalid or does not match these filters."
        ) from exc
