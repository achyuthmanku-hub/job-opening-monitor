"""Application Tracker (Level 3): saved -> applied -> interview -> offer.

Local JSON store (``data/applications.json`` by default, gitignored via
``data/*.json`` — same convention as the feedback loop). Deterministic,
no API keys: follow-up drafts are template-based.

Stage transitions (validated, deliberately simple):
    saved     -> applied | rejected
    applied   -> interview | rejected
    interview -> offer | rejected
    offer     -> rejected          (e.g. declined / withdrawn)
    rejected  -> (terminal)
Re-setting the current stage is a no-op update (notes/dates can change).

Follow-up rule: an application in ``applied`` is follow-up due when its
explicit ``follow_up_date`` is today/past, or when >= 7 days have passed
since the later of ``applied_date`` and the last stage update.

Stats definitions (denominator = applications with an ``applied_date``,
i.e. that actually reached ``applied``):
    response_rate  = ever reached interview/offer / applied
    interview_rate = ever reached interview/offer / applied
                     (an offer implies an interview happened; rejections
                     are not counted as responses because current stage
                     alone cannot distinguish a reply from silence)
    offer_rate     = currently at offer / applied
    avg_days_waiting_followup = mean days since applied_date among
                     follow-up-due applications

Run:
    python scripts/application_tracker.py demo
    python scripts/application_tracker.py add --company "Sample Bank" \
        --title "Senior Data Analyst" --stage applied --match-score 87
    python scripts/application_tracker.py list
    python scripts/application_tracker.py update <id> --stage interview
    python scripts/application_tracker.py stats
    python scripts/application_tracker.py follow-ups
    python scripts/application_tracker.py draft <id>
"""

from __future__ import annotations

import argparse
import json
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.config import DATA_DIR, ROOT

DEFAULT_STORE = DATA_DIR / "applications.json"
SAMPLE_PATH = ROOT / "evaluation" / "sample_applications.json"
STAGES = ("saved", "applied", "interview", "offer", "rejected")
TRANSITIONS: dict[str, set[str]] = {
    "saved": {"applied", "rejected"},
    "applied": {"interview", "rejected"},
    "interview": {"offer", "rejected"},
    "offer": {"rejected"},
    "rejected": set(),
}
FOLLOW_UP_DAYS = 7


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _parse_date(value: str) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


@dataclass
class Application:
    company: str
    title: str
    id: str = ""
    url: str = ""
    location: str = ""
    match_score: Optional[float] = None
    source: str = ""
    applied_date: str = ""  # ISO date, set when stage reaches applied
    stage: str = "saved"
    notes: str = ""
    follow_up_date: str = ""  # ISO date, optional explicit reminder
    created_at: str = ""
    updated_at: str = ""
    stage_history: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return vars(self)


class ApplicationStore:
    """JSON-file-backed application storage (local only)."""

    def __init__(self, path: Path = DEFAULT_STORE) -> None:
        self.path = Path(path)

    def load(self) -> list[Application]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        rows = raw.get("applications", []) if isinstance(raw, dict) else raw
        return [
            Application(**{k: v for k, v in row.items() if k in Application.__dataclass_fields__})
            for row in rows
            if isinstance(row, dict)
        ]

    def _save(self, apps: list[Application]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([app.to_dict() for app in apps], indent=2) + "\n",
            encoding="utf-8",
        )

    def add(self, app: Application, today: Optional[date] = None) -> Application:
        today = today or _today()
        if app.stage not in STAGES:
            raise ValueError(f"stage must be one of {STAGES}, got {app.stage!r}")
        if not app.company.strip() or not app.title.strip():
            raise ValueError("company and title are required")
        app.id = app.id or uuid.uuid4().hex[:8]
        app.created_at = app.created_at or today.isoformat()
        app.updated_at = today.isoformat()
        if app.stage in ("applied", "interview", "offer") and not app.applied_date:
            app.applied_date = today.isoformat()
        if not app.stage_history:
            app.stage_history = [{"stage": app.stage, "date": today.isoformat()}]
        apps = self.load()
        if any(existing.id == app.id for existing in apps):
            raise ValueError(f"application id already exists: {app.id}")
        apps.append(app)
        self._save(apps)
        return app

    def get(self, app_id: str) -> Application:
        for app in self.load():
            if app.id == app_id:
                return app
        raise KeyError(f"no application with id {app_id!r}")

    def update(
        self,
        app_id: str,
        today: Optional[date] = None,
        **changes: Any,
    ) -> Application:
        """Update fields; a ``stage`` change is transition-validated."""
        today = today or _today()
        apps = self.load()
        for app in apps:
            if app.id != app_id:
                continue
            new_stage = changes.pop("stage", None)
            if new_stage is not None and new_stage != app.stage:
                validate_transition(app.stage, new_stage)
                app.stage = new_stage
                app.stage_history.append({"stage": new_stage, "date": today.isoformat()})
                if new_stage == "applied" and not app.applied_date:
                    app.applied_date = today.isoformat()
            for key, value in changes.items():
                if key not in Application.__dataclass_fields__ or key == "id":
                    raise ValueError(f"unknown or immutable field: {key}")
                if value is not None:
                    setattr(app, key, value)
            app.updated_at = today.isoformat()
            self._save(apps)
            return app
        raise KeyError(f"no application with id {app_id!r}")

    def delete(self, app_id: str) -> bool:
        apps = self.load()
        kept = [app for app in apps if app.id != app_id]
        if len(kept) == len(apps):
            return False
        self._save(kept)
        return True


def validate_transition(current: str, new: str) -> None:
    if new not in STAGES:
        raise ValueError(f"stage must be one of {STAGES}, got {new!r}")
    if new == current:
        return
    if new not in TRANSITIONS.get(current, set()):
        allowed = ", ".join(sorted(TRANSITIONS.get(current, set()))) or "none (terminal)"
        raise ValueError(f"cannot move {current} -> {new}; allowed: {allowed}")


def days_since_applied(app: Application, today: date) -> Optional[int]:
    applied = _parse_date(app.applied_date)
    return (today - applied).days if applied else None


def is_follow_up_due(app: Application, today: Optional[date] = None) -> bool:
    today = today or _today()
    if app.stage != "applied":
        return False
    explicit = _parse_date(app.follow_up_date)
    if explicit is not None:
        return explicit <= today
    applied = _parse_date(app.applied_date)
    if applied is None:
        return False
    last_touch = max(applied, _parse_date(app.updated_at) or applied)
    return (today - last_touch).days >= FOLLOW_UP_DAYS


def follow_ups(apps: list[Application], today: Optional[date] = None) -> list[Application]:
    today = today or _today()
    due = [app for app in apps if is_follow_up_due(app, today)]
    due.sort(key=lambda app: app.applied_date or "9999-12-31")
    return due


def _ever_reached(app: Application, stages: set[str]) -> bool:
    seen = {row.get("stage") for row in app.stage_history} | {app.stage}
    return bool(seen & stages)


def compute_stats(apps: list[Application], today: Optional[date] = None) -> dict[str, Any]:
    today = today or _today()
    by_stage = {stage: sum(1 for app in apps if app.stage == stage) for stage in STAGES}
    applied_apps = [app for app in apps if app.applied_date]
    applied_count = len(applied_apps)
    responded = sum(1 for app in applied_apps if _ever_reached(app, {"interview", "offer"}))
    offers = by_stage["offer"]
    due = follow_ups(apps, today)
    waiting = [days for app in due if (days := days_since_applied(app, today)) is not None]

    def rate(numerator: int) -> Optional[float]:
        return round(numerator / applied_count, 3) if applied_count else None

    return {
        "total": len(apps),
        "by_stage": by_stage,
        "applied_count": applied_count,
        "response_rate": rate(responded),
        "interview_rate": rate(responded),
        "offer_rate": rate(offers),
        "follow_up_due": len(due),
        "avg_days_waiting_followup": round(sum(waiting) / len(waiting), 1) if waiting else None,
        "as_of": today.isoformat(),
    }


def follow_up_draft(app: Application, today: Optional[date] = None, sender: str = "") -> str:
    """Polite template follow-up email. Deterministic, no LLM/API key."""
    today = today or _today()
    days = days_since_applied(app, today)
    when = f"on {app.applied_date}" if app.applied_date else "recently"
    elapsed = f" ({days} days ago)" if days is not None else ""
    score_line = (
        f" The role was a strong match for my background "
        f"(match score {app.match_score:.0f}/100 in my tracker)."
        if app.match_score is not None
        else " The role is a strong match for my background."
    )
    sign_off = f"\n\nBest regards,\n{sender}" if sender else "\n\nBest regards"
    return (
        f"Subject: Following up — {app.title} application\n\n"
        f"Hello {app.company} hiring team,\n\n"
        f"I applied for the {app.title} role {when}{elapsed} and wanted to "
        f"follow up on my application.{score_line} I remain very interested "
        f"in the opportunity and would welcome the chance to discuss how my "
        f"experience could contribute to your team.\n\n"
        f"Please let me know if any additional information would be helpful. "
        f"Thank you for your time and consideration."
        f"{sign_off}"
    )


def load_sample() -> tuple[list[Application], date]:
    """Fictional sample applications + fixed sample 'today' (deterministic)."""
    raw = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    today = _parse_date(raw.get("sample_today", "")) or _today()
    apps = [
        Application(**{k: v for k, v in row.items() if k in Application.__dataclass_fields__})
        for row in raw.get("applications", [])
    ]
    return apps, today


def _print_app(app: Application, today: date) -> None:
    score = f"  score={app.match_score:.0f}" if app.match_score is not None else ""
    due = "  FOLLOW-UP DUE" if is_follow_up_due(app, today) else ""
    print(
        f"{app.id}  [{app.stage:9s}] {app.title} @ {app.company}"
        f"{score}  applied={app.applied_date or '-'}{due}"
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Application Tracker (Level 3)")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--today", default="", help="Override today (YYYY-MM-DD), for demos/tests")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Add an application")
    add.add_argument("--company", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--url", default="")
    add.add_argument("--location", default="")
    add.add_argument("--match-score", type=float, default=None)
    add.add_argument("--source", default="")
    add.add_argument("--stage", choices=STAGES, default="saved")
    add.add_argument("--applied-date", default="")
    add.add_argument("--follow-up-date", default="")
    add.add_argument("--notes", default="")

    listing = sub.add_parser("list", help="List applications")
    listing.add_argument("--stage", choices=STAGES, default=None)

    update = sub.add_parser("update", help="Update stage/notes/dates")
    update.add_argument("id")
    update.add_argument("--stage", choices=STAGES, default=None)
    update.add_argument("--notes", default=None)
    update.add_argument("--follow-up-date", default=None)

    sub.add_parser("stats", help="Show tracker statistics")
    sub.add_parser("follow-ups", help="List follow-up-due applications")
    draft = sub.add_parser("draft", help="Print a follow-up email draft")
    draft.add_argument("id")
    draft.add_argument("--sender", default="")
    sub.add_parser("demo", help="Sample-data stats, follow-ups and a draft")

    args = parser.parse_args(argv)
    today = _parse_date(args.today) or _today()

    if args.command == "demo":
        apps, sample_today = load_sample()
        print(f"Sample applications (fictional, as of {sample_today.isoformat()}):")
        for app in apps:
            _print_app(app, sample_today)
        print("\nStats:", json.dumps(compute_stats(apps, sample_today), indent=2))
        due = follow_ups(apps, sample_today)
        if due:
            print(f"\nFollow-up draft for {due[0].title} @ {due[0].company}:\n")
            print(follow_up_draft(due[0], sample_today))
        return 0

    store = ApplicationStore(args.store)
    try:
        if args.command == "add":
            app = store.add(
                Application(
                    company=args.company,
                    title=args.title,
                    url=args.url,
                    location=args.location,
                    match_score=args.match_score,
                    source=args.source,
                    stage=args.stage,
                    applied_date=args.applied_date,
                    follow_up_date=args.follow_up_date,
                    notes=args.notes,
                ),
                today=today,
            )
            _print_app(app, today)
        elif args.command == "list":
            for app in store.load():
                if args.stage is None or app.stage == args.stage:
                    _print_app(app, today)
        elif args.command == "update":
            app = store.update(
                args.id,
                today=today,
                stage=args.stage,
                notes=args.notes,
                follow_up_date=args.follow_up_date,
            )
            _print_app(app, today)
        elif args.command == "stats":
            print(json.dumps(compute_stats(store.load(), today), indent=2))
        elif args.command == "follow-ups":
            due = follow_ups(store.load(), today)
            if not due:
                print("No follow-ups due.")
            for app in due:
                _print_app(app, today)
        elif args.command == "draft":
            print(follow_up_draft(store.get(args.id), today, sender=args.sender))
    except (KeyError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
