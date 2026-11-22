from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NotificationPreferences(BaseModel):
    email: bool = True
    product_updates: bool = False


class AccountSettingsRead(BaseModel):
    id: UUID
    display_name: str
    version: int
    email: str | None
    email_verified: bool
    language: str
    timezone: str
    notification_preferences: NotificationPreferences

    model_config = ConfigDict(from_attributes=True)


class AccountSettingsUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    language: str | None = Field(
        default=None,
        min_length=2,
        max_length=16,
        pattern=r"^[a-z]{2}(-[A-Z]{2})?$",
    )
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    notification_preferences: NotificationPreferences | None = None


class AccountRequestRead(BaseModel):
    id: UUID
    kind: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AccountRequestPage(BaseModel):
    items: list[AccountRequestRead]
