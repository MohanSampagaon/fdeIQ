from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from fdiq.taxonomy.schemas import TaxonomyNodeRead

Availability = Literal["available", "limited", "unavailable"]
VerificationTrack = Literal["identity", "skills_assessment", "product_credential"]
VerificationStatus = Literal["not_started", "pending", "verified", "rejected", "expired"]


def _empty_uuid_list() -> list[UUID]:
    return []


class ProfileSkillInput(BaseModel):
    taxonomy_id: UUID
    proficiency: int = Field(ge=1, le=5)
    evidence: str = Field(default="", max_length=1000)


class ProjectInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    summary: str = Field(min_length=10, max_length=1000)
    role: str = Field(default="", max_length=120)
    technologies: list[str] = Field(default_factory=list, max_length=20)


class FDEProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str = Field(min_length=3, max_length=200)
    bio: str = Field(min_length=20, max_length=4000)
    location: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=2, max_length=80)
    timezone: str = Field(min_length=1, max_length=64)
    languages: list[str] = Field(min_length=1, max_length=12)
    availability: Availability
    capacity_hours: int = Field(ge=0, le=60)
    engagement_preferences: list[str] = Field(min_length=1, max_length=8)
    skills: list[ProfileSkillInput] = Field(min_length=1, max_length=40)
    domains: list[UUID] = Field(default_factory=_empty_uuid_list, max_length=12)
    products: list[UUID] = Field(min_length=1, max_length=20)
    projects: list[ProjectInput] = Field(min_length=1, max_length=8)


class ProfileSkillRead(ProfileSkillInput):
    name: str


class FDEProjectRead(ProjectInput):
    id: UUID

    model_config = ConfigDict(from_attributes=True)


class FDEProfileRead(BaseModel):
    id: UUID
    user_id: UUID
    display_name: str
    headline: str
    bio: str
    location: str
    region: str
    timezone: str
    languages: list[str]
    availability: Availability
    capacity_hours: int
    engagement_preferences: list[str]
    status: Literal["draft", "published"]
    completeness: int
    version: int
    skills: list[ProfileSkillRead]
    domains: list[TaxonomyNodeRead]
    products: list[TaxonomyNodeRead]
    projects: list[FDEProjectRead]


class VerificationStatusRead(BaseModel):
    track: VerificationTrack
    status: VerificationStatus
    expires_at: datetime | None


class VerificationQueueItemRead(VerificationStatusRead):
    user_id: UUID
    display_name: str
    headline: str
    evidence_available: bool
    evidence_filename: str | None
    submitted_at: datetime | None
    review_notes: str | None


class VerificationReview(BaseModel):
    status: Literal["verified", "rejected"]
    review_notes: str = Field(default="", max_length=2000)
    expires_at: datetime | None = None


class PublicSkillRead(BaseModel):
    id: UUID
    name: str
    proficiency: int


class PublicProjectRead(BaseModel):
    title: str
    summary: str


class DiscoveryProfileRead(BaseModel):
    user_id: UUID
    display_name: str
    headline: str
    bio: str
    location: str
    region: str
    timezone: str
    languages: list[str]
    availability: Availability
    capacity_hours: int
    domains: list[str]
    products: list[str]
    skills: list[PublicSkillRead]
    projects: list[PublicProjectRead]
    identity_status: VerificationStatus
    is_synthetic: bool
    completeness: int


class DiscoveryPage(BaseModel):
    items: list[DiscoveryProfileRead]
    next_cursor: str | None
    total: int


class DiscoveryFacets(BaseModel):
    skills: list[TaxonomyNodeRead]
    domains: list[TaxonomyNodeRead]
    products: list[TaxonomyNodeRead]
    regions: list[str]
    timezones: list[str]
