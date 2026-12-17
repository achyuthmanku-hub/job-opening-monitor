"""Market Intelligence (Level 5): aggregate insights from a job corpus.

Computes, from a corpus of postings (the synthetic sample corpus by
default, or any JSON export in the same shape):

- skill demand overall and by role family (ontology extraction, same
  canonical skill names as the NLP pipeline / Skill Gap Coach),
- skill demand trend between the earliest and latest period present
  (percentage points, with a small-sample guard),
- salary medians (range midpoints) overall / by role / by location,
  always reported with the number of postings behind each median,
- hiring velocity: postings per company, per period, remote share,
- role-family demand share,
- a weekly-style markdown report with headline insights computed from
  the data.

Every number is computed from the input corpus. The bundled corpus is
synthetic sample data — its medians and trends are NOT real market
statistics. Point it at a real export from live scans for real signals.
Stdlib + PyYAML only (via the skill parser); no API keys.

Run:
    python scripts/market_intelligence.py demo
    python scripts/market_intelligence.py --input jobs.json \
        --out report.md --print
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src.config import ROOT
from src.nlp.jd_parser import extract_skills
from src.skill_gap import load_jobs

DEFAULT_JOBS = ROOT / "evaluation" / "sample_market_jobs.json"
MIN_PERIOD_POSTINGS = 20  # below this, trends are noise — say so instead
MIN_SALARY_N = 3  # below this, a "median" is anecdote — still shown, flagged


def role_family(title: str) -> str:
    """Map a posting title to a coarse role family."""
    text = title.lower()
    if "ai engineer" in text or "genai" in text or "machine learning" in text:
        return "AI Engineer"
    if "senior data analyst" in text or "sr. data analyst" in text:
        return "Senior Data Analyst"
    if "data engineer" in text or "analytics engineer" in text:
        return "Data Engineer"
    if "bi analyst" in text or "business intelligence" in text or "bi developer" in text:
        return "BI Analyst"
    if "data analyst" in text:
        return "Data Analyst"
    return "Other"


def _period(job: dict[str, Any]) -> Optional[str]:
    date = str(job.get("posted_date") or "")
    return date[:7] if len(date) >= 7 and date[4] == "-" else None


def _skills(job: dict[str, Any]) -> list[str]:
    if job.get("skills"):
        return sorted({str(s).lower() for s in job["skills"]})
    return extract_skills(f"{job.get('title', '')}\n{job.get('description', '')}")


def _salary_midpoint(job: dict[str, Any]) -> Optional[float]:
    low, high = job.get("salary_min"), job.get("salary_max")
    values = [float(v) for v in (low, high) if isinstance(v, (int, float)) and v > 0]
    return sum(values) / len(values) if values else None


def _pct(count: int, total: int) -> float:
    return round(100.0 * count / total, 1) if total else 0.0


@dataclass
class SalaryStat:
    group: str
    median: Optional[float]
    n: int

    def to_dict(self) -> dict[str, Any]:
        return {"group": self.group, "median": self.median, "n": self.n}


@dataclass
class MarketReport:
    corpus_size: int
    periods: list[str] = field(default_factory=list)
    skill_demand: list[dict[str, Any]] = field(default_factory=list)
    skill_demand_by_role: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    skill_trends: list[dict[str, Any]] = field(default_factory=list)
    trend_note: Optional[str] = None
    salary_overall: Optional[SalaryStat] = None
    salary_by_role: list[SalaryStat] = field(default_factory=list)
    salary_by_location: list[SalaryStat] = field(default_factory=list)
    postings_by_company: list[dict[str, Any]] = field(default_factory=list)
    postings_by_period: list[dict[str, Any]] = field(default_factory=list)
    remote_share_pct: float = 0.0
    role_demand: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "corpus_size": self.corpus_size,
            "periods": self.periods,
            "skill_demand": self.skill_demand,
            "skill_demand_by_role": self.skill_demand_by_role,
            "skill_trends": self.skill_trends,
            "trend_note": self.trend_note,
            "salary_overall": self.salary_overall.to_dict() if self.salary_overall else None,
            "salary_by_role": [s.to_dict() for s in self.salary_by_role],
            "salary_by_location": [s.to_dict() for s in self.salary_by_location],
            "postings_by_company": self.postings_by_company,
            "postings_by_period": self.postings_by_period,
            "remote_share_pct": self.remote_share_pct,
            "role_demand": self.role_demand,
        }


def _demand_rows(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: Counter = Counter()
    for job in jobs:
        counts.update(_skills(job))
    total = len(jobs)
    rows = [
        {"skill": skill, "postings": count, "demand_pct": _pct(count, total)}
        for skill, count in counts.items()
    ]
    rows.sort(key=lambda r: (-r["demand_pct"], r["skill"]))
    return rows


def _salary_stats(jobs: list[dict[str, Any]], key: str) -> list[SalaryStat]:
    groups: dict[str, list[float]] = defaultdict(list)
    for job in jobs:
        midpoint = _salary_midpoint(job)
        if midpoint is not None:
            groups[str(job.get(key) or "Unknown")].append(midpoint)
    stats = [
        SalaryStat(group=name, median=round(statistics.median(values)), n=len(values))
        for name, values in groups.items()
    ]
    stats.sort(key=lambda s: (-(s.median or 0), s.group))
    return stats


def analyze_market(jobs: list[dict[str, Any]]) -> MarketReport:
    """Compute all Market Intelligence aggregates from ``jobs``."""
    total = len(jobs)
    for job in jobs:
        job["_role"] = role_family(str(job.get("title", "")))

    by_role: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for job in jobs:
        by_role[job["_role"]].append(job)

    periods = sorted({p for job in jobs if (p := _period(job))})
    by_period: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for job in jobs:
        if period := _period(job):
            by_period[period].append(job)

    # --- skill trend: earliest vs latest period, guarded ---
    trends: list[dict[str, Any]] = []
    trend_note: Optional[str] = None
    if len(periods) < 2:
        trend_note = "Trend unavailable: corpus covers fewer than two periods."
    else:
        first, last = periods[0], periods[-1]
        if min(len(by_period[first]), len(by_period[last])) < MIN_PERIOD_POSTINGS:
            trend_note = (
                f"Trend withheld: smallest period has "
                f"{min(len(by_period[first]), len(by_period[last]))} postings "
                f"(< {MIN_PERIOD_POSTINGS}); percentage-point moves would be noise."
            )
        else:
            early = {r["skill"]: r["demand_pct"] for r in _demand_rows(by_period[first])}
            late = {r["skill"]: r["demand_pct"] for r in _demand_rows(by_period[last])}
            for skill in sorted(set(early) | set(late)):
                change = round(late.get(skill, 0.0) - early.get(skill, 0.0), 1)
                trends.append(
                    {
                        "skill": skill,
                        "from_period": first,
                        "to_period": last,
                        "from_pct": early.get(skill, 0.0),
                        "to_pct": late.get(skill, 0.0),
                        "change_pp": change,
                        "direction": "rising"
                        if change > 0
                        else "falling"
                        if change < 0
                        else "flat",
                    }
                )
            trends.sort(key=lambda r: (-abs(r["change_pp"]), r["skill"]))

    salary_values = [m for job in jobs if (m := _salary_midpoint(job)) is not None]
    remote = sum(1 for job in jobs if "remote" in str(job.get("location", "")).lower())
    companies = Counter(str(job.get("company") or "Unknown") for job in jobs)

    report = MarketReport(
        corpus_size=total,
        periods=periods,
        skill_demand=_demand_rows(jobs),
        skill_demand_by_role={
            role: _demand_rows(rows)[:10] for role, rows in sorted(by_role.items())
        },
        skill_trends=trends,
        trend_note=trend_note,
        salary_overall=(
            SalaryStat("overall", round(statistics.median(salary_values)), len(salary_values))
            if salary_values
            else None
        ),
        salary_by_role=_salary_stats(jobs, "_role"),
        salary_by_location=_salary_stats(jobs, "location"),
        postings_by_company=[
            {"company": name, "postings": count, "share_pct": _pct(count, total)}
            for name, count in companies.most_common()
        ],
        postings_by_period=[{"period": p, "postings": len(by_period[p])} for p in periods],
        remote_share_pct=_pct(remote, total),
        role_demand=[
            {"role": role, "postings": len(rows), "share_pct": _pct(len(rows), total)}
            for role, rows in sorted(by_role.items(), key=lambda kv: -len(kv[1]))
        ],
    )
    for job in jobs:
        job.pop("_role", None)
    return report


def _money(value: Optional[float]) -> str:
    return f"${value:,.0f}" if value is not None else "—"


def render_markdown(report: MarketReport, *, sample: bool = True) -> str:
    label = (
        "sample corpus — fictional postings/salaries, not real market data"
        if sample
        else "input corpus"
    )
    lines = [
        "# Market Intelligence — weekly-style report",
        "",
        f"Corpus: **{report.corpus_size} postings** ({label}). "
        f"Periods: {', '.join(report.periods) or 'none dated'}.",
        "",
        "## Headline insights (computed from this corpus)",
        "",
    ]
    if report.skill_demand:
        top = report.skill_demand[0]
        lines.append(
            f"- Top skill: **{top['skill']}** in {top['demand_pct']:.1f}% of postings ({top['postings']}/{report.corpus_size})."
        )
    rising = [t for t in report.skill_trends if t["direction"] == "rising"]
    if rising:
        fast = max(rising, key=lambda t: t["change_pp"])
        lines.append(
            f"- Fastest-rising skill: **{fast['skill']}** {fast['from_pct']:.1f}% → {fast['to_pct']:.1f}% "
            f"(+{fast['change_pp']:.1f} pp, {fast['from_period']} → {fast['to_period']})."
        )
    elif report.trend_note:
        lines.append(f"- Skill trend: {report.trend_note}")
    if report.salary_by_role:
        best = report.salary_by_role[0]
        lines.append(
            f"- Highest median salary by role: **{best.group}** {_money(best.median)} (n={best.n} postings with salary)."
        )
    if report.salary_by_location:
        best = report.salary_by_location[0]
        lines.append(
            f"- Highest median salary by location: **{best.group}** {_money(best.median)} (n={best.n})."
        )
    if report.postings_by_company:
        top_co = report.postings_by_company[0]
        lines.append(
            f"- Most postings: **{top_co['company']}** with {top_co['postings']} ({top_co['share_pct']:.1f}% of corpus)."
        )
    lines.append(f"- Remote share: **{report.remote_share_pct:.1f}%** of postings.")

    lines += ["", "## Skill demand", "", "| Skill | Postings | Demand |", "|---|---:|---:|"]
    lines += [
        f"| {r['skill']} | {r['postings']} | {r['demand_pct']:.1f}% |"
        for r in report.skill_demand[:15]
    ]

    lines += ["", "## Skill trend (earliest vs latest period)", ""]
    if report.trend_note:
        lines.append(report.trend_note)
    else:
        lines += ["| Skill | From | To | Change |", "|---|---:|---:|---:|"]
        lines += [
            f"| {t['skill']} | {t['from_pct']:.1f}% | {t['to_pct']:.1f}% | {t['change_pp']:+.1f} pp |"
            for t in report.skill_trends[:12]
        ]

    lines += ["", "## Salary intelligence (range midpoints, postings with salary only)", ""]
    if report.salary_overall:
        lines.append(
            f"Overall median: **{_money(report.salary_overall.median)}** (n={report.salary_overall.n})."
        )
    lines += ["", "| Role | Median | n |", "|---|---:|---:|"]
    lines += [f"| {s.group} | {_money(s.median)} | {s.n} |" for s in report.salary_by_role]
    lines += ["", "| Location | Median | n |", "|---|---:|---:|"]
    lines += [f"| {s.group} | {_money(s.median)} | {s.n} |" for s in report.salary_by_location]
    lines.append("")
    lines.append(f"Medians with n < {MIN_SALARY_N} are anecdotes, not signals — n is always shown.")

    lines += ["", "## Hiring velocity", "", "| Company | Postings | Share |", "|---|---:|---:|"]
    lines += [
        f"| {r['company']} | {r['postings']} | {r['share_pct']:.1f}% |"
        for r in report.postings_by_company[:10]
    ]
    lines += ["", "| Period | Postings |", "|---|---:|"]
    lines += [f"| {r['period']} | {r['postings']} |" for r in report.postings_by_period]

    lines += ["", "## Role demand", "", "| Role | Postings | Share |", "|---|---:|---:|"]
    lines += [
        f"| {r['role']} | {r['postings']} | {r['share_pct']:.1f}% |" for r in report.role_demand
    ]

    lines += [
        "",
        "## Method & limitations",
        "",
        "- Skills via ontology extraction (`data/skills_ontology.yaml`), same as Skill Gap Coach.",
        "- Salary = midpoint of the posted range; only postings with a salary count, n always shown.",
        "- Trend compares earliest vs latest month in the corpus and is withheld when a period "
        f"has < {MIN_PERIOD_POSTINGS} postings.",
        "- The bundled corpus is synthetic sample data: trends/medians demonstrate the method, "
        "they are not real market statistics. Real signals need time-series exports from live scans.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Market Intelligence (Level 5)")
    parser.add_argument("command", nargs="?", choices=["demo"], help="'demo' = sample corpus")
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_JOBS, help="Jobs JSON (list or {jobs: [...]})"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="Also write the markdown report here"
    )
    parser.add_argument("--print", action="store_true", dest="print_report")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of markdown")
    args = parser.parse_args(argv)

    report = analyze_market(load_jobs(args.input))
    markdown = render_markdown(report, sample=args.input == DEFAULT_JOBS)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    elif args.print_report or not args.out:
        print(markdown)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
