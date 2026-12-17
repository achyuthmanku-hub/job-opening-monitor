"""Skill Gap Coach: compare skill demand across job postings to a profile.

Analyzes a corpus of postings (the synthetic sample corpus by default, or
any JSON file in the same shape) and reports:

- how often each skill appears across the corpus (demand %),
- which in-demand skills the profile already has,
- the ranked gaps: in-demand skills the profile is missing.

Skill extraction reuses the existing ontology-based parser
(``src.nlp.jd_parser.extract_skills``), so demand numbers use the same
canonical skill names as the NLP pipeline. Stdlib + PyYAML only (via the
parser); no API keys, no ML downloads.

Run:
    python scripts/skill_gap.py
    python scripts/skill_gap.py --jobs evaluation/sample_jobs.json \
        --profile evaluation/sample_profile.json --title-contains analyst
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src.config import ROOT
from src.nlp.jd_parser import extract_skills

DEFAULT_JOBS = ROOT / "evaluation" / "sample_jobs.json"
DEFAULT_PROFILE = ROOT / "evaluation" / "sample_profile.json"


@dataclass
class SkillDemand:
    skill: str
    postings: int
    demand_pct: float
    in_profile: bool


@dataclass
class SkillGapReport:
    corpus_size: int
    profile_skills: list[str]
    demand: list[SkillDemand] = field(default_factory=list)

    @property
    def gaps(self) -> list[SkillDemand]:
        return [row for row in self.demand if not row.in_profile]

    @property
    def strengths(self) -> list[SkillDemand]:
        return [row for row in self.demand if row.in_profile]

    def to_dict(self) -> dict[str, Any]:
        return {
            "corpus_size": self.corpus_size,
            "profile_skills": self.profile_skills,
            "demand": [vars(row) for row in self.demand],
            "gaps": [vars(row) for row in self.gaps],
            "strengths": [vars(row) for row in self.strengths],
        }


def load_jobs(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return list(data.get("jobs", []))
    return list(data)


def load_profile(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def analyze_skill_gap(
    jobs: list[dict[str, Any]],
    profile_skills: list[str],
    *,
    title_contains: Optional[str] = None,
    min_demand_pct: float = 0.0,
    only_good_fit: bool = False,
) -> SkillGapReport:
    """Compute per-skill demand across ``jobs`` vs ``profile_skills``."""
    if only_good_fit:
        # For labelled corpora (like the sample set): coach against
        # target-role postings only, not every profession in the file.
        jobs = [job for job in jobs if job.get("label") == "good_fit"]
    if title_contains:
        needle = title_contains.lower()
        jobs = [job for job in jobs if needle in str(job.get("title", "")).lower()]
    profile = sorted({skill.lower() for skill in profile_skills})
    counts: Counter = Counter()
    for job in jobs:
        text = f"{job.get('title', '')}\n{job.get('description', '')}"
        for skill in extract_skills(text):
            counts[skill] += 1
    total = len(jobs)
    demand = [
        SkillDemand(
            skill=skill,
            postings=count,
            demand_pct=round(100.0 * count / total, 1) if total else 0.0,
            in_profile=skill in profile,
        )
        for skill, count in counts.most_common()
        if total and 100.0 * count / total >= min_demand_pct
    ]
    demand.sort(key=lambda row: (-row.demand_pct, row.skill))
    return SkillGapReport(corpus_size=total, profile_skills=profile, demand=demand)


def render_markdown(report: SkillGapReport, *, title_contains: Optional[str] = None) -> str:
    scope = f" matching title filter `{title_contains}`" if title_contains else ""
    lines = [
        "# Skill Gap Coach — sample output",
        "",
        f"Corpus: **{report.corpus_size} postings**{scope} "
        "(synthetic sample corpus unless you point it at your own export).",
        f"Profile skills ({len(report.profile_skills)}): " + ", ".join(report.profile_skills),
        "",
        "## Ranked gaps — in demand, not in profile",
        "",
        "| Skill | Postings | Demand |",
        "|---|---:|---:|",
    ]
    for row in report.gaps[:15]:
        lines.append(f"| {row.skill} | {row.postings} | {row.demand_pct:.1f}% |")
    if not report.gaps:
        lines.append("| — | — | — |")
    lines += [
        "",
        "## Strengths — in demand and in profile",
        "",
        "| Skill | Postings | Demand |",
        "|---|---:|---:|",
    ]
    for row in report.strengths[:15]:
        lines.append(f"| {row.skill} | {row.postings} | {row.demand_pct:.1f}% |")
    if not report.strengths:
        lines.append("| — | — | — |")
    lines += [
        "",
        "Demand = share of corpus postings mentioning the skill (ontology-based "
        "extraction, `data/skills_ontology.yaml`). A gap is a learning signal, "
        "not proof a skill is required for every role.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Skill Gap Coach")
    parser.add_argument("--jobs", type=Path, default=DEFAULT_JOBS)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument(
        "--title-contains",
        default=None,
        help="Only analyze postings whose title contains this text",
    )
    parser.add_argument("--min-demand-pct", type=float, default=0.0)
    parser.add_argument(
        "--only-good-fit",
        action="store_true",
        help="Labelled corpora only: analyze good_fit postings (target roles)",
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="Also write the markdown report to this path"
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of markdown")
    args = parser.parse_args(argv)

    report = analyze_skill_gap(
        load_jobs(args.jobs),
        load_profile(args.profile).get("skills", []),
        title_contains=args.title_contains,
        min_demand_pct=args.min_demand_pct,
        only_good_fit=args.only_good_fit,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(render_markdown(report, title_contains=args.title_contains))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            render_markdown(report, title_contains=args.title_contains), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
