#!/usr/bin/env python3
"""Repair dead Greenhouse and Ashby board slugs in companies.yaml.

Same failure mode as Workday: boards return HTTP 200/404 with empty or missing
payloads when a company renames its hosted jobs page, and the daily scrape
reports success with zero jobs. This probes every configured board, tries
common slug variants, and replaces confirmed-dead sources with a LinkedIn
fallback so the company stays in the scan.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPANIES = ROOT / "companies.yaml"

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

ASHBY_QUERY = """
query ApiJobBoardWithTeams($organizationHostedJobsPageName: String!) {
  jobBoard: jobBoardWithTeams(
    organizationHostedJobsPageName: $organizationHostedJobsPageName
  ) {
    jobPostings { id }
  }
}
"""


def slug_guesses(company_name: str, current: str) -> list[str]:
    """Generate likely board tokens from the company name."""
    lowered = company_name.lower()
    compact = re.sub(r"[^a-z0-9]", "", lowered)
    dashed = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    underscored = dashed.replace("-", "_")
    no_inc = re.sub(r"\b(inc|llc|ltd|corp|corporation|co)\b", "", lowered)
    no_inc_compact = re.sub(r"[^a-z0-9]", "", no_inc)
    no_inc_dashed = re.sub(r"[^a-z0-9]+", "-", no_inc).strip("-")

    guesses = [
        current,
        compact,
        dashed,
        underscored,
        no_inc_compact,
        no_inc_dashed,
        f"{compact}inc",
        f"{dashed}-inc",
        f"{compact}hq",
        f"{dashed}-hq",
        f"{compact}careers",
        f"{dashed}-careers",
        f"{compact}jobs",
        f"{dashed}-jobs",
    ]
    # Known renames that do not follow the name.
    known = {
        "snowflake": ["snowflakecomputing", "snowflakedb"],
        "palantir": ["palantirtechnologies", "palantirtech"],
        "atlassian": ["atlassiancorporation", "atlassianpty"],
        "shopify": ["shopifyinc"],
        "hashicorp": ["hashicorpinc"],
        "confluent": ["confluentinc"],
        "databricks": ["databricksinc"],
        "crowdstrike": ["crowdstrikeinc"],
    }
    for key, alts in known.items():
        if key in compact or key in (current or "").lower():
            guesses.extend(alts)

    out: list[str] = []
    for guess in guesses:
        cleaned = (guess or "").strip().lower()
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def probe_greenhouse(session: requests.Session, slug: str, timeout: float = 10.0):
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    try:
        response = session.get(url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return "error", str(exc.__class__.__name__), 0

    if response.status_code == 429:
        return "rate_limited", 429, 0
    if response.status_code == 404:
        return "dead", 404, 0
    if response.status_code != 200:
        return "bad", response.status_code, 0

    try:
        jobs = response.json().get("jobs", []) or []
    except ValueError:
        return "bad", "non_json", 0
    return "ok", response.status_code, len(jobs)


def probe_ashby(session: requests.Session, slug: str, timeout: float = 10.0):
    url = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobBoardWithTeams"
    payload = {
        "operationName": "ApiJobBoardWithTeams",
        "variables": {"organizationHostedJobsPageName": slug},
        "query": ASHBY_QUERY,
    }
    try:
        response = session.post(
            url,
            json=payload,
            timeout=timeout,
            headers={"Content-Type": "application/json"},
        )
    except Exception as exc:  # noqa: BLE001
        return "error", str(exc.__class__.__name__), 0

    if response.status_code == 429:
        return "rate_limited", 429, 0
    if response.status_code >= 500:
        return "bad", response.status_code, 0

    try:
        body = response.json()
    except ValueError:
        return "bad", "non_json", 0

    board = (body.get("data") or {}).get("jobBoard")
    if board is None:
        # Ashby returns 200 with data.jobBoard=null for unknown orgs.
        return "dead", "null_board", 0
    jobs = board.get("jobPostings") or []
    return "ok", response.status_code, len(jobs)


def linkedin_guess(name: str) -> dict:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return {
        "type": "linkedin",
        "url": f"https://www.linkedin.com/company/{slug}/jobs",
    }


def repair_one(item: tuple[str, dict]) -> tuple[str, dict, str, Any, str]:
    name, src = item
    source_type = src.get("type")
    current = (src.get("slug") or "").strip()
    if not current:
        return name, src, "dead", "missing_slug", ""

    session = requests.Session()
    session.headers.update(UA)
    probe = probe_greenhouse if source_type == "greenhouse" else probe_ashby

    status, info, count = probe(session, current)
    if status == "ok":
        return name, src, "ok", count, current
    if status == "rate_limited":
        return name, src, "keep_rate_limited", info, current

    for guess in slug_guesses(name, current):
        if guess == current:
            continue
        st, info2, count2 = probe(session, guess)
        if st == "ok":
            fixed = dict(src)
            fixed["slug"] = guess
            return name, fixed, "fixed", count2, current
        if st == "rate_limited":
            return name, src, "keep_rate_limited", info2, current

    return name, src, "dead", info, current


def _replace_source(company: dict, source_type: str, original_slug: str) -> None:
    others = [
        s
        for s in company.get("sources", [])
        if not (s.get("type") == source_type and s.get("slug") == original_slug)
    ]
    if not others:
        others.append(linkedin_guess(company["name"]))
    else:
        # Prefer keeping other ATS sources; add LinkedIn only when this was the only board.
        has_ats = any(s.get("type") in {"greenhouse", "ashby", "lever", "workday"} for s in others)
        if not has_ats and not any(s.get("type") == "linkedin" for s in others):
            others.append(linkedin_guess(company["name"]))
    company["sources"] = others


def main() -> int:
    data = yaml.safe_load(COMPANIES.read_text())
    items = [
        (c["name"], s)
        for c in data["companies"]
        for s in c.get("sources", [])
        if s.get("type") in {"greenhouse", "ashby"}
    ]
    print(f"Probing {len(items)} Greenhouse/Ashby sources...", flush=True)

    results: dict[tuple[str, str, str], tuple[dict, str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i, (name, src, status, info, original_slug) in enumerate(
            pool.map(repair_one, items), 1
        ):
            key = (name, src.get("type", ""), original_slug)
            results[key] = (src, status, info)
            if status != "ok" or i % 50 == 0:
                print(
                    f"[{i}/{len(items)}] {status:18} {name} "
                    f"({src.get('type')}/{original_slug}): {info}",
                    flush=True,
                )

    counts = {
        "ok": 0,
        "fixed": 0,
        "keep_rate_limited": 0,
        "dead_replaced": 0,
        "by_type": {
            "greenhouse": {"ok": 0, "fixed": 0, "dead": 0},
            "ashby": {"ok": 0, "fixed": 0, "dead": 0},
        },
    }
    by_name = {c["name"]: c for c in data["companies"]}

    for (name, source_type, original_slug), (src, status, info) in results.items():
        company = by_name[name]
        type_counts = counts["by_type"].setdefault(
            source_type, {"ok": 0, "fixed": 0, "dead": 0}
        )
        if status == "ok":
            counts["ok"] += 1
            type_counts["ok"] += 1
            continue
        if status == "fixed":
            counts["fixed"] += 1
            type_counts["fixed"] += 1
            company["sources"] = [
                src
                if (s.get("type") == source_type and s.get("slug") == original_slug)
                else s
                for s in company["sources"]
            ]
            print(
                f"FIXED {name} ({source_type}) {original_slug} -> {src['slug']} ({info} jobs)",
                flush=True,
            )
            continue
        if status == "keep_rate_limited":
            counts["keep_rate_limited"] += 1
            continue

        counts["dead_replaced"] += 1
        type_counts["dead"] += 1
        _replace_source(company, source_type, original_slug)
        print(
            f"FALLBACK linkedin {name} (dead {source_type}/{original_slug})",
            flush=True,
        )

    before = len(data["companies"])
    data["companies"] = [c for c in data["companies"] if c.get("sources")]
    counts["companies_removed"] = before - len(data["companies"])
    counts["total_companies_now"] = len(data["companies"])
    counts["greenhouse_remaining"] = sum(
        1
        for c in data["companies"]
        for s in c.get("sources", [])
        if s.get("type") == "greenhouse"
    )
    counts["ashby_remaining"] = sum(
        1 for c in data["companies"] for s in c.get("sources", []) if s.get("type") == "ashby"
    )

    COMPANIES.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    print("\nSUMMARY", json.dumps(counts, indent=2), flush=True)
    (ROOT / "data" / "ats_board_repair_summary.json").write_text(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
