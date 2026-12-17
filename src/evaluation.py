"""Matching evaluation harness: does the matcher rank good fits first?

Runs two lightweight, deterministic scorers over a labelled sample set
(``evaluation/sample_jobs.json``, synthetic postings labelled good-fit /
bad-fit for the generic sample profile in
``evaluation/sample_profile.json``) and reports precision@5/10/20 and
recall@20:

1. ``local-keyword`` — the existing production fallback scorer,
   ``src.rag.scoring.score_resume_match_local`` (keyword overlap).
2. ``skill-overlap`` — a transparent scorer added with this harness:
   share of the job's extracted skills that the profile has, using the
   existing skill ontology. It mirrors what the RAG matcher is trying
   to capture, without torch/sentence-transformers downloads or API keys.

The full RAG matcher (embeddings + optional LLM) is NOT evaluated here —
it needs the ML extras and a database. These numbers measure ranking
quality of the deterministic paths on synthetic labels; treat them as a
regression harness, not a production accuracy claim.

Run:
    python scripts/evaluate_matching.py
    python scripts/evaluate_matching.py --out docs/evaluation.md
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from src.config import ROOT
from src.nlp.jd_parser import extract_skills
from src.rag.scoring import score_resume_match_local
from src.skill_gap import load_jobs, load_profile

DEFAULT_JOBS = ROOT / "evaluation" / "sample_jobs.json"
DEFAULT_PROFILE = ROOT / "evaluation" / "sample_profile.json"
Scorer = Callable[[dict[str, Any], dict[str, Any]], float]


def local_keyword_score(profile: dict[str, Any], job: dict[str, Any]) -> float:
    score, _summary = score_resume_match_local(
        str(profile.get("resume_text", "")),
        str(job.get("title", "")),
        str(job.get("description", "")),
    )
    return score


def skill_overlap_score(profile: dict[str, Any], job: dict[str, Any]) -> float:
    """Blended skill score (0-100): coverage ratio + matched-skill depth.

    Pure ratio (matched / job skills) ranks a posting mentioning one
    known skill above a rich posting matching six of eight, so the
    score blends ratio (70%) with matched-skill count capped at five
    (30%). The evaluation report shows why: near-miss postings with a
    couple of familiar skills otherwise float to the top.
    """
    job_skills = set(extract_skills(f"{job.get('title', '')}\n{job.get('description', '')}"))
    if not job_skills:
        return 0.0
    profile_skills = {str(skill).lower() for skill in profile.get("skills", [])}
    matched = len(job_skills & profile_skills)
    ratio = matched / len(job_skills)
    depth = min(matched, 5) / 5
    return round(100.0 * (0.7 * ratio + 0.3 * depth), 1)


SCORERS: dict[str, Scorer] = {
    "local-keyword (existing)": local_keyword_score,
    "skill-overlap (new)": skill_overlap_score,
}


@dataclass
class ScoredJob:
    job_id: str
    title: str
    company: str
    label: str
    score: float


@dataclass
class EvaluationResult:
    scorer: str
    total: int
    good_fit_total: int
    precision_at: dict[int, float] = field(default_factory=dict)
    recall_at_20: float = 0.0
    ranked: list[ScoredJob] = field(default_factory=list)

    @property
    def false_positives_top20(self) -> list[ScoredJob]:
        return [row for row in self.ranked[:20] if row.label != "good_fit"]

    @property
    def missed_good_fits(self) -> list[ScoredJob]:
        return [row for row in self.ranked[20:] if row.label == "good_fit"]


def evaluate(
    jobs: list[dict[str, Any]],
    profile: dict[str, Any],
    scorer_name: str,
    scorer: Scorer,
) -> EvaluationResult:
    ranked = sorted(
        (
            ScoredJob(
                job_id=str(job.get("id", "")),
                title=str(job.get("title", "")),
                company=str(job.get("company", "")),
                label=str(job.get("label", "")),
                score=scorer(profile, job),
            )
            for job in jobs
        ),
        key=lambda row: (-row.score, row.job_id),
    )
    good_total = sum(1 for row in ranked if row.label == "good_fit")
    precision = {}
    for k in (5, 10, 20):
        top = ranked[:k]
        precision[k] = (
            round(sum(1 for row in top if row.label == "good_fit") / len(top), 3) if top else 0.0
        )
    recall = (
        round(sum(1 for row in ranked[:20] if row.label == "good_fit") / good_total, 3)
        if good_total
        else 0.0
    )
    return EvaluationResult(
        scorer=scorer_name,
        total=len(ranked),
        good_fit_total=good_total,
        precision_at=precision,
        recall_at_20=recall,
        ranked=ranked,
    )


def run_all(
    jobs_path: Path = DEFAULT_JOBS, profile_path: Path = DEFAULT_PROFILE
) -> list[EvaluationResult]:
    jobs = load_jobs(jobs_path)
    profile = load_profile(profile_path)
    return [evaluate(jobs, profile, name, scorer) for name, scorer in SCORERS.items()]


def render_markdown(results: list[EvaluationResult]) -> str:
    first = results[0]
    lines = [
        "# Matching evaluation — labelled sample set",
        "",
        f"Dataset: **{first.total} synthetic postings** "
        f"({first.good_fit_total} good-fit / {first.total - first.good_fit_total} bad-fit) "
        "labelled for the generic sample profile in `evaluation/sample_profile.json`. "
        "Companies are fictional; labels are by role/skill fit, assigned when the "
        "sample was authored.",
        "",
        "Scorers are the deterministic, no-API-key paths. The full RAG matcher "
        "(sentence-transformer embeddings + optional LLM) is not measured here — "
        "it needs the ML extras and a database. Treat this as a regression "
        "harness for ranking quality, not a production accuracy claim.",
        "",
        "| Scorer | Precision@5 | Precision@10 | Precision@20 | Recall@20 |",
        "|---|---:|---:|---:|---:|",
    ]
    for result in results:
        lines.append(
            f"| {result.scorer} | {result.precision_at[5]:.2f} | "
            f"{result.precision_at[10]:.2f} | {result.precision_at[20]:.2f} | "
            f"{result.recall_at_20:.2f} |"
        )
    for result in results:
        lines += [
            "",
            f"## {result.scorer}",
            "",
            "Top 10 ranked:",
            "",
            "| Rank | Score | Label | Title | Company |",
            "|---:|---:|---|---|---|",
        ]
        for rank, row in enumerate(result.ranked[:10], start=1):
            lines.append(
                f"| {rank} | {row.score:.1f} | {row.label} | {row.title} | {row.company} |"
            )
        lines += ["", "Failures in the top 20 (bad-fit ranked too high):", ""]
        if result.false_positives_top20:
            for row in result.false_positives_top20:
                lines.append(
                    f"- {row.title} @ {row.company} — score {row.score:.1f}, label {row.label}"
                )
        else:
            lines.append("- None.")
        lines += ["", "Good fits missed below rank 20:", ""]
        if result.missed_good_fits:
            for row in result.missed_good_fits:
                lines.append(
                    f"- {row.title} @ {row.company} — score {row.score:.1f}, label {row.label}"
                )
        else:
            lines.append("- None.")
    lines += [
        "",
        "## Limitations",
        "",
        "- Synthetic postings and labels; real ATS descriptions are longer and noisier.",
        "- The sample set is vocabulary-separable, so the keyword scorer saturates;",
        "  sparse good-fit descriptions with no ontology skills score 0 on skill-overlap.",
        "- The skill-overlap scorer only sees skills in `data/skills_ontology.yaml`.",
        "- Scores are ranking signals, not calibrated probabilities.",
        "",
        "Reproduce: `python scripts/evaluate_matching.py`",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Matching evaluation harness")
    parser.add_argument("--jobs", type=Path, default=DEFAULT_JOBS)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument(
        "--out", type=Path, default=None, help="Also write the markdown report to this path"
    )
    parser.add_argument("--json", action="store_true", help="Print metrics as JSON")
    args = parser.parse_args(argv)

    results = run_all(args.jobs, args.profile)
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "scorer": result.scorer,
                        "total": result.total,
                        "good_fit_total": result.good_fit_total,
                        "precision_at": result.precision_at,
                        "recall_at_20": result.recall_at_20,
                    }
                    for result in results
                ],
                indent=2,
            )
        )
    else:
        print(render_markdown(results))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(render_markdown(results), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
