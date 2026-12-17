"""Feedback loop v1: thumbs up/down on alerts, used to re-rank matches.

Deliberately simple and transparent — no model training. Each vote is
stored in a local JSON file (``data/feedback.json`` by default, which is
gitignored via ``data/*.json``). Re-ranking applies two capped,
explainable adjustments to a job's base match score:

- company adjustment: mean vote for that company, scaled to at most
  +/- COMPANY_CAP points;
- skill adjustment: mean vote across jobs sharing each of the job's
  skills, averaged over its skills, scaled to at most +/- SKILL_CAP.

So consistently down-voted companies/skills sink and up-voted ones rise,
but feedback can never override a large base-score difference. Every
adjusted job carries the reasons, so the ranking stays auditable.

Run:
    python scripts/feedback.py add --job-id good-01 --company "Sample Bank" \
        --title "Senior Data Analyst" --skills sql,python --vote up
    python scripts/feedback.py list
    python scripts/feedback.py demo   # sample re-ranking, before/after
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.config import DATA_DIR

DEFAULT_STORE = DATA_DIR / "feedback.json"
COMPANY_CAP = 10.0
SKILL_CAP = 5.0


@dataclass
class FeedbackEntry:
    job_id: str
    company: str
    title: str
    skills: list[str]
    vote: int  # +1 thumbs up, -1 thumbs down
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return vars(self)


class FeedbackStore:
    """JSON-file-backed vote storage (local only, no personal data)."""

    def __init__(self, path: Path = DEFAULT_STORE) -> None:
        self.path = path

    def load(self) -> list[FeedbackEntry]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        return [FeedbackEntry(**row) for row in raw if isinstance(row, dict)]

    def add(self, entry: FeedbackEntry) -> FeedbackEntry:
        if entry.vote not in (1, -1):
            raise ValueError("vote must be +1 (up) or -1 (down)")
        entry.skills = sorted({skill.lower() for skill in entry.skills})
        if not entry.created_at:
            entry.created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entries = self.load()
        entries.append(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([row.to_dict() for row in entries], indent=2) + "\n",
            encoding="utf-8",
        )
        return entry


@dataclass
class RankedJob:
    job_id: str
    title: str
    company: str
    skills: list[str]
    base_score: float
    adjusted_score: float
    reasons: list[str] = field(default_factory=list)


def _mean_vote(entries: list[FeedbackEntry]) -> Optional[float]:
    if not entries:
        return None
    return sum(entry.vote for entry in entries) / len(entries)


def rerank(jobs: list[dict[str, Any]], entries: list[FeedbackEntry]) -> list[RankedJob]:
    """Return jobs sorted by feedback-adjusted score, best first.

    Each job dict needs ``id``, ``title``, ``company``, ``skills`` and
    ``score`` (the base match score, e.g. from the RAG/local scorer).
    """
    ranked: list[RankedJob] = []
    for job in jobs:
        company = str(job.get("company", ""))
        skills = sorted({str(skill).lower() for skill in job.get("skills", [])})
        base = float(job.get("score", 0.0))
        adjustment = 0.0
        reasons: list[str] = []

        company_mean = _mean_vote(
            [entry for entry in entries if entry.company.lower() == company.lower()]
        )
        if company_mean:
            delta = company_mean * COMPANY_CAP
            adjustment += delta
            reasons.append(f"company feedback {delta:+.1f}")

        skill_means = []
        for skill in skills:
            mean = _mean_vote([entry for entry in entries if skill in entry.skills])
            if mean is not None:
                skill_means.append(mean)
        if skill_means:
            delta = (sum(skill_means) / len(skill_means)) * SKILL_CAP
            if delta:
                adjustment += delta
                reasons.append(f"skill feedback {delta:+.1f}")

        ranked.append(
            RankedJob(
                job_id=str(job.get("id", "")),
                title=str(job.get("title", "")),
                company=company,
                skills=skills,
                base_score=round(base, 1),
                adjusted_score=round(base + adjustment, 1),
                reasons=reasons,
            )
        )
    ranked.sort(key=lambda row: (-row.adjusted_score, row.job_id))
    return ranked


def _demo() -> int:
    jobs = [
        {
            "id": "a",
            "title": "Senior Data Analyst",
            "company": "Sample Bank",
            "skills": ["sql", "python"],
            "score": 80.0,
        },
        {
            "id": "b",
            "title": "Data Analyst",
            "company": "Example Health",
            "skills": ["sql", "excel"],
            "score": 82.0,
        },
        {
            "id": "c",
            "title": "AI Engineer",
            "company": "Demo AI Labs",
            "skills": ["rag", "langgraph"],
            "score": 78.0,
        },
    ]
    entries = [
        FeedbackEntry("x1", "Sample Bank", "Data Analyst", ["sql", "python"], 1),
        FeedbackEntry("x2", "Sample Bank", "BI Analyst", ["sql", "tableau"], 1),
        FeedbackEntry("x3", "Example Health", "Data Analyst", ["sql", "excel"], -1),
    ]
    print("Sample re-ranking (synthetic votes: Sample Bank up x2, Example Health down x1)")
    for row in rerank(jobs, entries):
        print(
            f"  {row.adjusted_score:5.1f} (base {row.base_score:.1f}) "
            f"{row.title} @ {row.company}  {'; '.join(row.reasons)}"
        )
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Alert feedback loop (v1)")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="Record a thumbs up/down vote")
    add.add_argument("--job-id", required=True)
    add.add_argument("--company", required=True)
    add.add_argument("--title", default="")
    add.add_argument("--skills", default="", help="Comma-separated skills")
    add.add_argument("--vote", choices=["up", "down"], required=True)
    sub.add_parser("list", help="List stored votes")
    sub.add_parser("demo", help="Show sample re-ranking with synthetic votes")
    args = parser.parse_args(argv)

    if args.command == "demo":
        return _demo()
    store = FeedbackStore(args.store)
    if args.command == "add":
        entry = store.add(
            FeedbackEntry(
                job_id=args.job_id,
                company=args.company,
                title=args.title,
                skills=[s.strip() for s in args.skills.split(",") if s.strip()],
                vote=1 if args.vote == "up" else -1,
            )
        )
        print(
            f"Recorded {'up' if entry.vote > 0 else 'down'} vote for {entry.job_id} "
            f"@ {entry.company} in {store.path}"
        )
        return 0
    for entry in store.load():
        print(
            f"{entry.created_at}  {'up  ' if entry.vote > 0 else 'down'}  "
            f"{entry.job_id}  {entry.title} @ {entry.company}  {entry.skills}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
