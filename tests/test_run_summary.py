"""Operational run-summary metrics emitted by the monitor."""

import json

from src import monitor
from src.monitor import RunSummary, fetch_all_jobs


def _settings_with_two_sources():
    return {
        "companies": [
            {"name": "GoodCo", "sources": [{"type": "ok"}]},
            {"name": "BadCo", "sources": [{"type": "boom"}]},
            {"name": "WeirdCo", "sources": [{"type": "unknown-ats"}]},
        ]
    }


def test_fetch_all_jobs_tracks_source_outcomes(monkeypatch, make_job):
    def ok_scraper(company, source, settings):
        return [make_job("Java Developer")]

    def failing_scraper(company, source, settings):
        raise RuntimeError("scrape failed")

    monkeypatch.setattr(monitor, "SCRAPERS", {"ok": ok_scraper, "boom": failing_scraper})

    summary = RunSummary()
    jobs = fetch_all_jobs(_settings_with_two_sources(), summary)

    assert len(jobs) == 1
    # Unknown source types are skipped, not counted as attempts.
    assert summary.sources_total == 2
    assert summary.sources_ok == 1
    assert summary.sources_failed == 1
    assert summary.failed_sources == ["BadCo (boom)"]
    assert summary.jobs_fetched == 1


def test_fetch_all_jobs_works_without_a_summary(monkeypatch, make_job):
    monkeypatch.setattr(monitor, "SCRAPERS", {"ok": lambda c, s, st: [make_job("Dev")]})

    jobs = fetch_all_jobs({"companies": [{"name": "GoodCo", "sources": [{"type": "ok"}]}]})

    assert len(jobs) == 1


def test_success_rate_handles_zero_sources():
    assert RunSummary().source_success_rate == 0.0


def test_summary_round_trips_through_json(tmp_path):
    summary = RunSummary(
        started_at="2026-07-25T09:00:00+00:00",
        duration_seconds=42.5,
        sources_total=200,
        sources_ok=190,
        sources_failed=10,
        failed_sources=["BadCo (workday)"],
        jobs_fetched=1500,
        jobs_matched=40,
        jobs_new=7,
    )
    out = tmp_path / "last_run_summary.json"

    summary.write(out)
    payload = json.loads(out.read_text())

    assert payload["sources_ok"] == 190
    assert payload["source_success_rate_pct"] == 95.0
    assert payload["jobs_new"] == 7
