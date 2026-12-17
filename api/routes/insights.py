"""Insights endpoints: demo status, skill gap, and alert feedback.

Demo/skill-gap reads run on the synthetic sample corpus (no DB needed)
and are labelled as sample data. Feedback writes require an
authenticated user, like every other write endpoint.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from api.deps.auth import require_user
from src.config import ROOT
from src.db.models import User
from src.demo_dashboard import build_demo_data
from src.feedback import FeedbackEntry, FeedbackStore
from src.interview_prep import build_prep_pack, render_markdown
from src.market_intelligence import analyze_market
from src.market_intelligence import render_markdown as render_market_markdown
from src.skill_gap import analyze_skill_gap, load_jobs, load_profile

router = APIRouter(prefix="/api/insights", tags=["insights"])


class FeedbackRequest(BaseModel):
    job_id: str
    company: str
    title: str = ""
    skills: list[str] = Field(default_factory=list)
    vote: int = Field(description="+1 thumbs up, -1 thumbs down")


@router.get("/demo-status")
def demo_status() -> dict:
    """Sample-data status snapshot (companies, top matches, evaluation)."""
    return {"sample_data": True, **build_demo_data()}


@router.get("/skill-gap")
def skill_gap(title_contains: Optional[str] = None) -> dict:
    """Skill demand vs the sample profile, over the sample corpus."""
    jobs = load_jobs(ROOT / "evaluation" / "sample_jobs.json")
    profile = load_profile(ROOT / "evaluation" / "sample_profile.json")
    report = analyze_skill_gap(jobs, profile.get("skills", []), title_contains=title_contains)
    return {"sample_data": True, **report.to_dict()}


@router.get("/market-intelligence")
def market_intelligence() -> dict:
    """Market Intelligence (Level 5) over the synthetic sample corpus.

    Read-only aggregate over sample data, like demo-status/skill-gap —
    no personal data, so no auth. Every number is computed from the
    sample corpus and labelled sample; not real market statistics.
    """
    jobs = load_jobs(ROOT / "evaluation" / "sample_market_jobs.json")
    report = analyze_market(jobs)
    return {"sample_data": True, **report.to_dict(), "markdown": render_market_markdown(report)}


@router.post("/feedback")
def record_feedback(
    payload: FeedbackRequest,
    user: User = Depends(require_user),
) -> dict:
    """Record a thumbs up/down vote for re-ranking (feedback loop v1)."""
    if payload.vote not in (1, -1):
        return {"ok": False, "detail": "vote must be +1 or -1"}
    entry = FeedbackStore().add(
        FeedbackEntry(
            job_id=payload.job_id,
            company=payload.company,
            title=payload.title,
            skills=payload.skills,
            vote=payload.vote,
        )
    )
    return {"ok": True, "entry": entry.to_dict()}


class InterviewPrepRequest(BaseModel):
    title: str
    company: str = ""
    description: str = ""
    profile_skills: list[str] = Field(default_factory=list)
    match_score: Optional[float] = None


@router.post("/interview-prep")
def interview_prep(
    payload: InterviewPrepRequest,
    user: User = Depends(require_user),
) -> dict:
    """Interview Prep Agent (Level 4): prep pack for a posting + profile.

    Authenticated because the profile is personal data, like feedback
    writes and the tracker. Deterministic, no API key required.
    ``prep_recommended`` is true when the match score is >= 85.
    """
    job = {
        "title": payload.title,
        "company": payload.company,
        "description": payload.description,
    }
    profile = {"skills": payload.profile_skills}
    pack = build_prep_pack(job, profile, match_score=payload.match_score)
    return {**pack.to_dict(), "markdown": render_markdown(pack)}
