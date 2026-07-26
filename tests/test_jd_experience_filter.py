"""JD enrichment path used by the daily monitor."""

from src import monitor
from src.monitor import _apply_jd_experience_filter


def test_jd_filter_rejects_high_year_requirements(monkeypatch, make_job):
    job = make_job("Software Engineer")

    monkeypatch.setattr(
        monitor,
        "fetch_job_description",
        lambda job, settings: "Requires 10+ years of professional experience.",
    )

    kept = _apply_jd_experience_filter(
        [job],
        {
            "experience_filter_enabled": True,
            "experience_min_years": 1,
            "experience_max_years": 5,
        },
    )
    assert kept == []


def test_jd_filter_keeps_in_band_requirements(monkeypatch, make_job):
    job = make_job("Software Engineer")

    monkeypatch.setattr(
        monitor,
        "fetch_job_description",
        lambda job, settings: "3+ years of experience with Java and Spring Boot.",
    )

    kept = _apply_jd_experience_filter(
        [job],
        {
            "experience_filter_enabled": True,
            "experience_min_years": 1,
            "experience_max_years": 5,
        },
    )
    assert kept == [job]


def test_jd_filter_skipped_when_experience_disabled(monkeypatch, make_job):
    called = []

    def boom(job, settings):
        called.append(job)
        raise AssertionError("should not fetch")

    monkeypatch.setattr(monitor, "fetch_job_description", boom)
    job = make_job("Software Engineer")
    kept = _apply_jd_experience_filter([job], {"experience_filter_enabled": False})
    assert kept == [job]
    assert called == []
