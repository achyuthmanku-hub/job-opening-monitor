"""Exclude-keyword role filtering and undated-posting source allow-list."""

from src.filters import job_matches_filters, matches_posted_window, matches_role


def test_exclude_keywords_override_positive_match(make_job, settings):
    job = make_job("Software Engineer, Machine Learning", location="Austin, TX")
    assert matches_role(job, settings["keywords"])
    assert not matches_role(job, settings["keywords"], exclude_keywords=["machine learning"])
    settings = {**settings, "exclude_keywords": ["machine learning"]}
    assert not job_matches_filters(job, settings)


def test_backend_engineer_not_excluded_by_unrelated_keyword(make_job, settings):
    job = make_job("Backend Engineer", location="Austin, TX")
    settings = {**settings, "exclude_keywords": ["machine learning", "qa engineer"]}
    assert job_matches_filters(job, settings)


def test_undated_greenhouse_rejected_when_not_in_allow_list(make_job):
    job = make_job(posted_at="", source="greenhouse:acme")
    assert not matches_posted_window(
        job,
        0,
        168,
        allow_missing_posted_time=True,
        missing_posted_time_sources=["ashby", "career_portal"],
    )


def test_undated_ashby_allowed_when_in_allow_list(make_job):
    job = make_job(posted_at="", source="ashby:ramp")
    assert matches_posted_window(
        job,
        0,
        168,
        allow_missing_posted_time=True,
        missing_posted_time_sources=["ashby", "career_portal"],
    )


def test_dated_greenhouse_still_passes_window(make_job):
    job = make_job(posted_at="Posted Today", source="greenhouse:acme")
    assert matches_posted_window(
        job,
        0,
        168,
        allow_missing_posted_time=True,
        missing_posted_time_sources=["ashby"],
    )
