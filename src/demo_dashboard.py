"""Static demo dashboard generated from the synthetic sample corpus.

The full stack (``docker compose up``) serves the real dashboard from
Postgres. This generator produces a self-contained HTML snapshot from
sample data so the project can be demoed with no database, no Docker
and no API keys — every number on the page is labelled sample/demo,
except configured-coverage figures already stated in the README
(1,000 companies / 8 ATS types / 99 Workday sources).

Run:
    python scripts/build_demo_dashboard.py   # writes docs/demo-dashboard.html
"""

from __future__ import annotations

import argparse
import html
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.config import ROOT
from src.evaluation import run_all
from src.skill_gap import analyze_skill_gap, load_jobs, load_profile

DEFAULT_OUT = ROOT / "docs" / "demo-dashboard.html"


def build_demo_data() -> dict:
    jobs = load_jobs(ROOT / "evaluation" / "sample_jobs.json")
    profile = load_profile(ROOT / "evaluation" / "sample_profile.json")
    results = run_all()
    best = results[-1]  # skill-overlap scorer
    gap = analyze_skill_gap(jobs, profile.get("skills", []))
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "companies_configured": 1000,
        "ats_types": 8,
        "workday_sources": 99,
        "sample_jobs_scanned": len(jobs),
        "top_matches": [
            {
                "title": row.title,
                "company": row.company,
                "score": row.score,
                "label": row.label,
            }
            for row in best.ranked[:8]
        ],
        "evaluation": [
            {
                "scorer": result.scorer,
                "precision_at_20": result.precision_at[20],
                "recall_at_20": result.recall_at_20,
            }
            for result in results
        ],
        "top_gaps": [{"skill": row.skill, "demand_pct": row.demand_pct} for row in gap.gaps[:8]],
        "top_strengths": [
            {"skill": row.skill, "demand_pct": row.demand_pct} for row in gap.strengths[:8]
        ],
    }


def render_html(data: dict) -> str:
    def esc(value: object) -> str:
        return html.escape(str(value))

    match_rows = "\n".join(
        f"<tr><td>{esc(row['score'])}</td><td>{esc(row['title'])}</td>"
        f"<td>{esc(row['company'])}</td><td>{esc(row['label'])}</td></tr>"
        for row in data["top_matches"]
    )
    eval_rows = "\n".join(
        f"<tr><td>{esc(row['scorer'])}</td><td>{row['precision_at_20']:.2f}</td>"
        f"<td>{row['recall_at_20']:.2f}</td></tr>"
        for row in data["evaluation"]
    )
    gap_items = (
        "\n".join(
            f"<li>{esc(row['skill'])} — {row['demand_pct']:.1f}% of sample postings</li>"
            for row in data["top_gaps"]
        )
        or "<li>No gaps in sample corpus</li>"
    )
    strength_items = "\n".join(
        f"<li>{esc(row['skill'])} — {row['demand_pct']:.1f}% of sample postings</li>"
        for row in data["top_strengths"]
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Job Opening Monitor — demo dashboard (sample data)</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:960px;padding:0 1rem;color:#1f2328}}
.cards{{display:flex;gap:1rem;flex-wrap:wrap}}
.card{{border:1px solid #d0d7de;border-radius:12px;padding:1rem 1.25rem;min-width:160px}}
.card b{{font-size:1.6rem;display:block}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #eaeef2;padding:.45rem .6rem;text-align:left}}
.note{{color:#57606a}}
</style></head><body>
<h1>Job Opening Monitor — demo dashboard</h1>
<p class="note">Sample/demo snapshot generated {esc(data["generated_at"])} from the synthetic
corpus in <code>evaluation/</code>. Coverage figures are the configured totals from the
README; match/evaluation/skill numbers are measured on the sample set. The live
dashboard runs with <code>docker compose up</code> against Postgres.</p>
<div class="cards">
<div class="card"><b>{data["companies_configured"]:,}</b>companies configured</div>
<div class="card"><b>{data["ats_types"]}</b>ATS types</div>
<div class="card"><b>{data["workday_sources"]}</b>Workday sources (was ~40% working)</div>
<div class="card"><b>{data["sample_jobs_scanned"]}</b>sample jobs scanned</div>
</div>
<h2>Top matches (sample, skill-overlap scorer)</h2>
<table><tr><th>Score</th><th>Title</th><th>Company</th><th>Label</th></tr>
{match_rows}</table>
<h2>Matching evaluation (sample)</h2>
<table><tr><th>Scorer</th><th>Precision@20</th><th>Recall@20</th></tr>
{eval_rows}</table>
<h2>Skill Gap Coach (sample corpus)</h2>
<h3>Top gaps</h3><ul>{gap_items}</ul>
<h3>Top strengths</h3><ul>{strength_items}</ul>
</body></html>
"""


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build static demo dashboard")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_html(build_demo_data()), encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
