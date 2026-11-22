from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TaxonomyKind = Literal["skill", "domain", "product", "role"]


class TaxonomyNodeRead(BaseModel):
    id: UUID
    kind: TaxonomyKind
    parent_id: UUID | None
    slug: str
    name: str
    description: str
    synonyms: list[str]
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class TaxonomyNodeCreate(BaseModel):
    kind: TaxonomyKind
    parent_id: UUID | None = None
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    synonyms: list[str] = Field(default_factory=list, max_length=30)


class TaxonomyNodeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    synonyms: list[str] | None = Field(default=None, max_length=30)
    is_active: bool | None = None
