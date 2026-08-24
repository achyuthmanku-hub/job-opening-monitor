import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models import JobPosting  # noqa: E402


@pytest.fixture
def make_job():
    """Build a JobPosting with sensible defaults; override any field per test."""

    def _make(
        title: str = "Software Engineer",
        *,
        company: str = "Acme",
        location: str = "Austin, TX",
        url: str = "https://example.com/jobs/1",
        source: str = "greenhouse",
        posted_at: str = "Posted Today",
    ) -> JobPosting:
        return JobPosting(
            company=company,
            title=title,
            url=url,
            source=source,
            location=location,
            posted_at=posted_at,
        )

    return _make


@pytest.fixture
def settings():
    """Filter settings mirroring the shipped config defaults."""
    return {
        "keywords": [
            "software engineer",
            "software developer",
            "java developer",
            "sr java developer",
            "full stack java developer",
            "full stack developer",
            "senior software engineer",
            "platform engineer",
            "j2ee",
            "backend engineer",
        ],
        "exclude_keywords": [],
        "us_only": True,
        "posted_min_hours": 0.0,
        "posted_max_hours": 48.0,
        "allow_missing_posted_time": True,
        "missing_posted_time_sources": [
            "ashby",
            "career_portal",
            "linkedin",
            "lever",
            "indeed",
            "glassdoor",
        ],
        "experience_filter_enabled": True,
        "experience_min_years": 1,
        "experience_max_years": 5,
    }
