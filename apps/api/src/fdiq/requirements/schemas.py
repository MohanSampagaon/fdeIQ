from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RequirementStatus = Literal[
    "clarifying",
    "summary_review",
    "confirmed",
    "in_validation",
    "validated",
    "changes_requested",
    "archived",
]
SummarySection = Literal["problem", "outcome", "scope", "constraints", "general"]


class RequirementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    problem: str = Field(min_length=12, max_length=8000)
    title: str = Field(default="", max_length=200)


class RequirementSummaryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    problem: str = Field(min_length=10, max_length=4000)
    outcome: str = Field(min_length=10, max_length=4000)
    scope: str = Field(min_length=10, max_length=4000)
    constraints: str = Field(min_length=5, max_length=4000)


class ClarificationAnswer(BaseModel):
    answer: str = Field(default="", max_length=4000)
    skip: bool = False


class ClarificationQuestion(BaseModel):
    id: UUID
    sequence: int
    question: str
    answer: str | None
    skipped: bool
    ai_simulated: bool

    model_config = ConfigDict(from_attributes=True)


class CapabilityTagRead(BaseModel):
    taxonomy_id: UUID
    name: str
    confidence: float = Field(ge=0, le=1)


class RequirementSummaryRead(BaseModel):
    version: int
    problem: str
    outcome: str
    scope: str
    constraints: str
    confirmed_at: datetime | None
    ai_generated: bool
    simulated: bool
    tags: list[CapabilityTagRead] = Field(default_factory=lambda: list[CapabilityTagRead]())


class RequirementRead(BaseModel):
    id: UUID
    org_id: UUID
    created_by_user_id: UUID
    title: str
    problem: str
    status: RequirementStatus
    version: int
    active_question_id: UUID | None
    assigned_expert_user_id: UUID | None
    assigned_to_me: bool = False
    sla_due_at: datetime | None
    created_at: datetime
    updated_at: datetime
    questions: list[ClarificationQuestion] = Field(
        default_factory=lambda: list[ClarificationQuestion]()
    )
    summary: RequirementSummaryRead | None = None


class RequirementListItem(BaseModel):
    id: UUID
    title: str
    problem: str
    status: RequirementStatus
    version: int
    updated_at: datetime
    assigned_expert_user_id: UUID | None = None
    sla_due_at: datetime | None = None


class SummaryEditRequest(RequirementSummaryUpdate):
    pass


class RequirementCommentCreate(BaseModel):
    section: SummarySection
    body: str = Field(min_length=1, max_length=2000)


class RequirementCommentRead(BaseModel):
    id: UUID
    summary_version: int
    section: SummarySection
    body: str
    author_user_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RequirementAttachmentRead(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RequirementNotificationRead(BaseModel):
    id: UUID
    requirement_id: UUID
    message: str
    created_at: datetime
    read_at: datetime | None


class RequirementReview(BaseModel):
    decision: Literal["validated", "changes_requested"]
    notes: str = Field(default="", max_length=4000)


class RequirementAssignment(BaseModel):
    assigned_expert_user_id: UUID | None = None


class ClarificationEvent(BaseModel):
    kind: Literal["question", "summary"]
    requirement_version: int
    question: ClarificationQuestion | None = None
    summary: RequirementSummaryRead | None = None
    ai_generated: Literal[True] = True
    simulated: bool
