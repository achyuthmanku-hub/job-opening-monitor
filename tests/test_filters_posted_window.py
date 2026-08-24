"""Posting-age parsing.

Workday reports whole days ("Posted 2 Days Ago") while Greenhouse reports ISO
timestamps, so both shapes have to land on comparable hour values.
"""

from datetime import datetime, timedelta, timezone

import pytest

from src.filters import _hours_since_posted, matches_posted_window

NOW = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("posted_at", "expected_hours"),
    [
        ("Posted Today", 12.0),
        ("Posted Yesterday", 24.0),
        ("Posted 2 Days Ago", 48.0),
        ("Posted 7 Days Ago", 168.0),
        ("Posted 30+ Days Ago", 720.0),
        ("3 hours ago", 3.0),
        ("30 minutes ago", 0.5),
    ],
)
def test_parses_relative_dates(posted_at, expected_hours):
    assert _hours_since_posted(posted_at, NOW) == pytest.approx(expected_hours)


def test_parses_iso_timestamp():
    posted = (NOW - timedelta(hours=6)).isoformat()
    assert _hours_since_posted(posted, NOW) == pytest.approx(6.0, abs=0.01)


@pytest.mark.parametrize("posted_at", ["", "   ", "sometime", None])
def test_unparseable_dates_return_none(posted_at):
    assert _hours_since_posted(posted_at, NOW) is None


def test_seven_day_window_keeps_recent_workday_posting(make_job):
    """Regression: a 25h window dropped nearly every day-granular Workday role."""
    job = make_job(posted_at="Posted 4 Days Ago")
    assert matches_posted_window(job, 0, 168, now=NOW)


def test_forty_eight_hour_window_keeps_workday_today_and_yesterday(make_job):
    assert matches_posted_window(make_job(posted_at="Posted Today"), 0, 48, now=NOW)
    assert matches_posted_window(make_job(posted_at="Posted Yesterday"), 0, 48, now=NOW)
    assert matches_posted_window(make_job(posted_at="Posted 2 Days Ago"), 0, 48, now=NOW)
    assert not matches_posted_window(make_job(posted_at="Posted 3 Days Ago"), 0, 48, now=NOW)


def test_window_excludes_stale_posting(make_job):
    job = make_job(posted_at="Posted 30+ Days Ago")
    assert not matches_posted_window(job, 0, 168, now=NOW)


def test_missing_date_respects_allow_flag(make_job):
    job = make_job(posted_at="")
    assert matches_posted_window(job, 0, 168, now=NOW, allow_missing_posted_time=True)
    assert not matches_posted_window(job, 0, 168, now=NOW, allow_missing_posted_time=False)
