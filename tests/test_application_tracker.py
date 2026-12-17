"""Tests for Level 3 Application Tracker."""

from datetime import date

import pytest

from src.application_tracker import (
    Application,
    ApplicationStore,
    compute_stats,
    follow_up_draft,
    follow_ups,
    is_follow_up_due,
    load_sample,
    validate_transition,
)

TODAY = date(2026, 12, 17)


def test_stage_transitions():
    validate_transition("saved", "applied")
    validate_transition("applied", "interview")
    validate_transition("interview", "offer")
    for stage in ("saved", "applied", "interview", "offer"):
        validate_transition(stage, "rejected")
    validate_transition("applied", "applied")  # no-op update allowed
    for current, new in [
        ("saved", "interview"),
        ("saved", "offer"),
        ("applied", "offer"),
        ("applied", "saved"),
        ("interview", "applied"),
        ("offer", "interview"),
        ("rejected", "applied"),
    ]:
        with pytest.raises(ValueError):
            validate_transition(current, new)


def test_store_crud_and_stage_history(tmp_path):
    store = ApplicationStore(tmp_path / "applications.json")
    app = store.add(
        Application(company="Sample Bank", title="Data Analyst", match_score=87),
        today=date(2026, 12, 1),
    )
    assert app.stage == "saved" and app.id
    app = store.update(app.id, today=date(2026, 12, 2), stage="applied")
    assert app.applied_date == "2026-12-02"
    assert [row["stage"] for row in app.stage_history] == ["saved", "applied"]
    with pytest.raises(ValueError):
        store.update(app.id, today=TODAY, stage="offer")  # must interview first
    app = store.update(app.id, today=TODAY, stage="interview", notes="Panel")
    assert store.get(app.id).notes == "Panel"
    assert len(store.load()) == 1
    assert store.delete(app.id) is True
    assert store.load() == []
    with pytest.raises(KeyError):
        store.get(app.id)


def test_follow_up_seven_day_rule():
    due = Application(
        company="X",
        title="A",
        stage="applied",
        applied_date="2026-12-10",
        updated_at="2026-12-10",
    )
    not_yet = Application(
        company="Y",
        title="B",
        stage="applied",
        applied_date="2026-12-11",
        updated_at="2026-12-11",
    )
    explicit = Application(
        company="Z",
        title="C",
        stage="applied",
        applied_date="2026-12-16",
        updated_at="2026-12-16",
        follow_up_date="2026-12-17",
    )
    interviewing = Application(
        company="W",
        title="D",
        stage="interview",
        applied_date="2026-11-01",
        updated_at="2026-11-01",
    )
    assert is_follow_up_due(due, TODAY) is True  # exactly 7 days
    assert is_follow_up_due(not_yet, TODAY) is False  # 6 days
    assert is_follow_up_due(explicit, TODAY) is True  # explicit date reached
    assert is_follow_up_due(interviewing, TODAY) is False
    assert [app.company for app in follow_ups([not_yet, due], TODAY)] == ["X"]


def test_sample_stats():
    apps, sample_today = load_sample()
    assert sample_today == TODAY and len(apps) == 12
    stats = compute_stats(apps, sample_today)
    assert stats["by_stage"] == {
        "saved": 2,
        "applied": 4,
        "interview": 3,
        "offer": 1,
        "rejected": 2,
    }
    assert stats["applied_count"] == 10
    # 5 of 10 applied ever reached interview/offer (incl. rejected-after-interview).
    assert stats["response_rate"] == 0.5
    assert stats["interview_rate"] == 0.5
    assert stats["offer_rate"] == 0.1
    assert stats["follow_up_due"] == 3
    assert stats["avg_days_waiting_followup"] == 11.7  # (16+12+7)/3
    assert compute_stats([], TODAY)["response_rate"] is None


def test_follow_up_draft():
    apps, sample_today = load_sample()
    draft = follow_up_draft(follow_ups(apps, sample_today)[0], sample_today)
    assert "Subject: Following up — Senior Data Analyst application" in draft
    assert "Sample Bank hiring team" in draft
    assert "2026-12-01 (16 days ago)" in draft
    assert "match score 91/100" in draft
