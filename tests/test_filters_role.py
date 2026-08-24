"""Role keyword matching, including the punctuation/suffix variants ATS boards use."""

import pytest

from src.filters import matches_role

KEYWORDS = [
    "software engineer",
    "software developer",
    "java developer",
    "sr java developer",
    "senior java developer",
    "full stack java developer",
    "java full stack developer",
    "full stack developer",
    "senior software engineer",
    "sr software engineer",
    "platform engineer",
    "senior platform engineer",
    "j2ee",
    "backend engineer",
]


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineer",
        "Senior Software Engineer",
        "Sr. Software Engineer",
        "Software Engineer, Backend",
        "software engineer",
        "SOFTWARE ENGINEER II",
        "Java Developer",
        "Sr Java Developer",
        "Senior Java Developer",
        "Full Stack Java Developer",
        "Java Full Stack Developer",
        "Senior Platform Engineer",
        "Platform Engineer",
    ],
)
def test_matches_plain_titles(make_job, title):
    assert matches_role(make_job(title), KEYWORDS)


@pytest.mark.parametrize(
    "title",
    [
        "Full-Stack Developer",
        "Full Stack Developer",
        "Back-End Engineer",
        "Java/J2EE Engineer",
        "J2EE Developer",
    ],
)
def test_normalizes_hyphens_and_slashes(make_job, title):
    """Boards write "Full-Stack" and "Java/J2EE"; keywords are written plainly."""
    assert matches_role(make_job(title), KEYWORDS)


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineering",
        "Director, Full Stack Software Engineering",
    ],
)
def test_engineer_matches_engineering(make_job, title):
    """ "Software Engineering" is the same role family as "software engineer"."""
    assert matches_role(make_job(title), KEYWORDS)


@pytest.mark.parametrize(
    "title",
    [
        "Data Analyst",
        "Product Manager",
        "Recruiter",
        "Mechanical Engineer",
        "Sales Development Representative",
    ],
)
def test_rejects_unrelated_titles(make_job, title):
    assert not matches_role(make_job(title), KEYWORDS)


def test_empty_keywords_matches_everything(make_job):
    assert matches_role(make_job("Anything At All"), [])
