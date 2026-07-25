from __future__ import annotations

import json
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=200)
    bootstrap_secret: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Required once the first user exists; must match BOOTSTRAP_SECRET.",
    )


class UserOut(BaseModel):
    id: int
    email: str
    name: str

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    user: UserOut
    api_key: str


class ApiKeyCreateRequest(BaseModel):
    label: str = "default"


class ApiKeyCreateResponse(BaseModel):
    id: int
    label: str
    key_prefix: str
    api_key: str


class AlertChannels(BaseModel):
    email: bool = True
    slack: bool = False
    discord: bool = False
    telegram: bool = False


WorkAuthorization = Literal["any", "h1b_ok", "no_sponsorship_needed"]


class UserPreferences(BaseModel):
    countries: list[str] = Field(default_factory=lambda: ["US"], max_length=50)
    work_authorization: WorkAuthorization = "any"
    skip_clearance: bool = True
    min_match_score: float = Field(default=70.0, ge=0.0, le=100.0)
    keywords: list[str] = Field(default_factory=list, max_length=100)
    alert_channels: AlertChannels = Field(default_factory=AlertChannels)


class PreferencesUpdate(BaseModel):
    countries: Optional[list[str]] = Field(default=None, max_length=50)
    work_authorization: Optional[WorkAuthorization] = None
    skip_clearance: Optional[bool] = None
    min_match_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    keywords: Optional[list[str]] = Field(default=None, max_length=100)
    alert_channels: Optional[AlertChannels] = None


class PreferencesResponse(BaseModel):
    user_id: int
    preferences: UserPreferences


def parse_preferences(raw: str) -> UserPreferences:
    if not raw or raw.strip() in ("", "{}"):
        return UserPreferences()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return UserPreferences()
        return UserPreferences(**data)
    except (json.JSONDecodeError, TypeError, ValueError):
        return UserPreferences()


def dump_preferences(prefs: UserPreferences) -> str:
    return json.dumps(prefs.model_dump(), separators=(",", ":"))


def merge_preferences(current: UserPreferences, update: PreferencesUpdate) -> UserPreferences:
    data = current.model_dump()
    patch = update.model_dump(exclude_unset=True)
    if "alert_channels" in patch and patch["alert_channels"] is not None:
        channels = data.get("alert_channels", {})
        channels.update(patch.pop("alert_channels"))
        data["alert_channels"] = channels
    data.update(patch)
    return UserPreferences(**data)
