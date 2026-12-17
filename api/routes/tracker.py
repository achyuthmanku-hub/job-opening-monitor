"""Application Tracker endpoints (Level 3).

Applications are personal data, so every endpoint requires an
authenticated user (same ``require_user`` pattern as feedback writes) —
unlike the sample-data insights reads. Storage is the local JSON store
from ``src.application_tracker`` (``data/applications.json``, gitignored).
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps.auth import require_user
from src.application_tracker import (
    Application,
    ApplicationStore,
    compute_stats,
    follow_up_draft,
    follow_ups,
    is_follow_up_due,
)
from src.db.models import User

router = APIRouter(prefix="/api/tracker", tags=["tracker"])


class ApplicationRequest(BaseModel):
    company: str
    title: str
    url: str = ""
    location: str = ""
    match_score: Optional[float] = None
    source: str = ""
    stage: str = "saved"
    applied_date: str = ""
    follow_up_date: str = ""
    notes: str = ""


class ApplicationUpdate(BaseModel):
    stage: Optional[str] = None
    notes: Optional[str] = None
    follow_up_date: Optional[str] = None


def _store() -> ApplicationStore:
    return ApplicationStore()


@router.get("/applications")
def list_applications(
    stage: Optional[str] = None,
    user: User = Depends(require_user),
) -> dict:
    apps = _store().load()
    if stage:
        apps = [app for app in apps if app.stage == stage]
    return {"applications": [app.to_dict() for app in apps]}


@router.post("/applications")
def create_application(
    payload: ApplicationRequest,
    user: User = Depends(require_user),
) -> dict:
    try:
        app = _store().add(Application(**payload.model_dump()))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "application": app.to_dict()}


@router.patch("/applications/{app_id}")
def update_application(
    app_id: str,
    payload: ApplicationUpdate,
    user: User = Depends(require_user),
) -> dict:
    try:
        app = _store().update(app_id, **payload.model_dump(exclude_none=True))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "application": app.to_dict()}


@router.get("/stats")
def tracker_stats(user: User = Depends(require_user)) -> dict:
    return compute_stats(_store().load())


@router.get("/follow-ups")
def tracker_follow_ups(user: User = Depends(require_user)) -> dict:
    due = follow_ups(_store().load())
    return {
        "follow_up_due": len(due),
        "applications": [{**app.to_dict(), "follow_up_due": is_follow_up_due(app)} for app in due],
    }


@router.get("/applications/{app_id}/draft")
def tracker_draft(app_id: str, user: User = Depends(require_user)) -> dict:
    try:
        app = _store().get(app_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": app.id, "draft": follow_up_draft(app)}
