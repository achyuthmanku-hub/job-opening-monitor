"""Experience-band filtering for the 1-5 year target."""

import pytest

from src.filters import job_matches_filters, matches_experience


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineer",
        "Senior Software Engineer",
        "Java Developer II",
        "Full Stack Java Developer",
    ],
)
def test_keeps_in_band_titles(make_job, title):
    assert matches_experience(make_job(title))


@pytest.mark.parametrize(
    "title",
    [
        "Staff Software Engineer",
        "Senior Staff Software Engineer",
        "Principal Engineer",
        "Distinguished Engineer",
        "Director of Engineering",
        "Engineering Manager",
        "Software Engineer III",
    ],
)
def test_rejects_staff_plus_titles(make_job, title):
    assert not matches_experience(make_job(title))


@pytest.mark.parametrize(
    "title", ["Software Engineering Intern", "Backend Internship - Summer 2026"]
)
def test_rejects_interns(make_job, title):
    assert not matches_experience(make_job(title))


def test_rejects_jd_requiring_more_years_than_band(make_job):
    job = make_job("Software Engineer")
    assert not matches_experience(job, extra_text="Requires 8+ years of experience.")


def test_accepts_jd_within_band(make_job):
    job = make_job("Software Engineer")
    assert matches_experience(job, extra_text="3+ years of experience required.")


def test_entry_level_titles_pass_without_stated_years(make_job):
    assert matches_experience(make_job("Junior Software Engineer"))


def test_parses_or_more_and_requires_forms(make_job):
    job = make_job("Software Engineer")
    assert not matches_experience(
        job, max_years=5, extra_text="Must have 8 or more years of experience."
    )
    assert not matches_experience(
        job, max_years=5, extra_text="Requires 10 years of professional experience."
    )
    assert matches_experience(
        job, max_years=5, extra_text="At least 3 years of professional experience."
    )


class TestFullPipeline:
    """job_matches_filters combines role, location, window, and experience."""

    def test_ideal_job_passes(self, make_job, settings):
        job = make_job(
            "Full Stack Java Developer",
            location="Dallas, TX",
            posted_at="Posted 2 Days Ago",
        )
        assert job_matches_filters(job, settings)

    @pytest.mark.parametrize(
        ("title", "location", "posted_at"),
        [
            ("Data Analyst", "Dallas, TX", "Posted Today"),  # wrong role
            ("Software Engineer", "Bengaluru, India", "Posted Today"),  # not US
            ("Staff Software Engineer", "Dallas, TX", "Posted Today"),  # too senior
            ("Software Engineer", "Dallas, TX", "Posted 30+ Days Ago"),  # too old
        ],
    )
    def test_each_filter_can_reject(self, make_job, settings, title, location, posted_at):
        job = make_job(title, location=location, posted_at=posted_at)
        assert not job_matches_filters(job, settings)
