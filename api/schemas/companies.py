from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, HttpUrl


class DiscoverRequest(BaseModel):
    url: HttpUrl = Field(description="Public careers page URL (http/https only)")
    company_name: Optional[str] = Field(default=None, max_length=200)
    add_to_yaml: bool = True
    probe: bool = True


class DiscoverResponse(BaseModel):
    ats_type: str
    company_name: str
    source: dict
    careers_url: str
    confidence: str
    added_to_yaml: bool
    company_id: Optional[int] = None


class ImportPackRequest(BaseModel):
    pack: str = Field(
        description="Pack filename under data/company_packs/, e.g. us_tech.yaml",
        # Filename only: no separators, no traversal.
        pattern=r"^[A-Za-z0-9_-]+\.(yaml|yml)$",
        max_length=100,
    )
    merge: bool = True


class ImportPackResponse(BaseModel):
    pack: str
    added: int
    updated: int
    skipped: int
    total: int


class TaskEnqueueResponse(BaseModel):
    task_id: str
    task_name: str


class TaskStatusResponse(BaseModel):
    task_id: str
    state: str
    ready: bool
    result: Optional[dict] = None
