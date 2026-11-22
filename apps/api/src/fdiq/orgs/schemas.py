from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class OrganizationRead(BaseModel):
    id: UUID
    name: str
    role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvitationCreate(BaseModel):
    email: str = Field(min_length=6, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvitationRead(BaseModel):
    email: str
    expires_at: datetime


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class MembershipRead(BaseModel):
    user_id: UUID
    role: str

    model_config = ConfigDict(from_attributes=True)


class SearchResult(BaseModel):
    id: UUID
    kind: str
    payload: dict[str, object]


class OrganizationExport(BaseModel):
    organization: OrganizationRead
    members: list[MembershipRead]
    records: list[SearchResult]


class ClarifyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ClarifyResponse(BaseModel):
    simulated: bool
    message: str
    questions: list[str]
