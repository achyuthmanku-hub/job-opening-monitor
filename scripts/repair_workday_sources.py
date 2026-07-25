#!/usr/bin/env python3
"""Smarter Workday repair: fix site/wd when possible; keep 429s; drop only confirmed-dead CXS."""

from __future__ import annotations

import concurrent.futures
import json
import re
import sys
from pathlib import Path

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
    "Content-Type": "application/json",
}
PAYLOAD = {
    "appliedFacets": {},
    "limit": 1,
    "offset": 0,
    "searchText": "software engineer",
}

# Known alternate careers pages when Workday CXS is gone.
CAREER_PORTAL_FALLBACKS = {
    "Walmart": "https://careers.walmart.com/us/en/search-results?keywords=software%20engineer",
    "Home Depot": "https://careers.homedepot.com/job-search-results/?keyword=software%20engineer",
    "Costco": "https://www.costco.com/jobs.html",
    "CVS Health": "https://jobs.cvshealth.com/us/en/search-results?keywords=software%20engineer",
    "Disney": "https://jobs.disneycareers.com/search-jobs/software%20engineer",
    "Boeing": "https://jobs.boeing.com/search-jobs/software%20engineer",
    "ServiceNow": "https://careers.servicenow.com/jobs/?search=software%20engineer",
    "Intuit": "https://jobs.intuit.com/search-jobs/software%20engineer",
    "Nike": "https://jobs.nike.com/search/?q=software%20engineer",
    "Starbucks": "https://starbucks.jobs/careers/search?keywords=software%20engineer",
    "Ford": "https://corporate.ford.com/careers.html",
    "General Motors": "https://careers.gm.com/us/en/search-results?keywords=software%20engineer",
    "Lockheed Martin": "https://www.lockheedmartinjobs.com/search-jobs/software%20engineer",
    "Northrop Grumman": "https://www.northropgrumman.com/jobs",
    "Verizon": "https://www.verizon.com/about/work",
    "AT&T": "https://www.att.jobs/search-jobs/software%20engineer",
    "UnitedHealth Group": "https://careers.unitedhealthgroup.com/job-search/?keyword=software%20engineer",
    "Johnson & Johnson": "https://www.careers.jnj.com/en-us/jobs?keywords=software%20engineer",
    "Merck": "https://jobs.merck.com/us/en/search-results?keywords=software%20engineer",
    "FedEx": "https://careers.fedex.com/jobs?keywords=software%20engineer",
    "UPS": "https://www.jobs-ups.com/search-jobs/software%20engineer",
    "American Airlines": "https://jobs.aa.com/search-jobs/software%20engineer",
    "Delta Air Lines": "https://delta.avature.net/careers/SearchJobs/?jobRecordsPerPage=10&",
    "United Airlines": "https://careers.united.com/us/en/search-results?keywords=software%20engineer",
    "Accenture": "https://www.accenture.com/us-en/careers/jobsearch?jk=software%20engineer",
    "Deloitte": "https://apply.deloitte.com/careers/SearchJobs/software%20engineer",
    "Qualcomm": "https://careers.qualcomm.com/careers/search?keywords=software%20engineer",
    "AMD": "https://careers.amd.com/careers-home/jobs?keywords=software%20engineer",
    "Autodesk": "https://careers.autodesk.com/search/?createNewAlert=false&q=software%20engineer",
    "Bloomberg": "https://careers.bloomberg.com/job/search?q=software%20engineer",
    "BlackRock": "https://careers.blackrock.com/search/?q=software%20engineer",
    "Citigroup": "https://jobs.citi.com/search-jobs/software%20engineer",
}


def cxs_url(tenant: str, wd: str, site: str) -> str:
    return f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"


def probe(session: requests.Session, tenant: str, wd: str, site: str, timeout: float = 8.0):
    url = cxs_url(tenant, wd, site)
    try:
        r = session.post(url, json=PAYLOAD, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return "error", f"{exc.__class__.__name__}", url
    ctype = r.headers.get("content-type", "")
    if r.status_code == 200 and "json" in ctype:
        total = r.json().get("total", len(r.json().get("jobPostings", [])))
        return "ok", total, url
    if r.status_code == 429:
        return "rate_limited", 429, url
    if r.status_code == 200 and "html" in ctype:
        return "html_wall", 200, url
    return "bad", r.status_code, url


def discover_site(session: requests.Session, tenant: str, wd: str) -> list[str]:
    sites: list[str] = []
    try:
        r = session.get(
            f"https://{tenant}.{wd}.myworkdayjobs.com/",
            timeout=8,
            allow_redirects=True,
        )
    except Exception:  # noqa: BLE001
        return sites
    m = re.search(r"myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)", r.url)
    if m:
        seg = m.group(1)
        if seg.lower() not in {"wday", "en-us", "en-gb"}:
            sites.append(seg)
    for hit in re.findall(
        rf"/wday/cxs/{re.escape(tenant)}/([^/\"'?]+)/", r.text, flags=re.I
    ):
        if hit not in sites:
            sites.append(hit)
    return sites


def site_guesses(company_name: str, current: str) -> list[str]:
    base = re.sub(r"[^A-Za-z0-9]", "", company_name)
    guesses = [
        current,
        "External",
        "Careers",
        "jobs",
        "careers",
        f"{base}Careers",
        f"{base}External",
        f"{base}CareerSite",
        f"{base}ExternalCareerSite",
        "External_Career_Site",
        "JobOpenings",
        "CorporateCareers",
    ]
    out: list[str] = []
    for g in guesses:
        if g and g not in out:
            out.append(g)
    return out


def repair_one(item: tuple[str, dict]) -> tuple[str, dict, str, object]:
    name, src = item
    session = requests.Session()
    session.headers.update(UA)

    tenant = src["tenant"]
    wd = src.get("wd", "wd1")
    site = src["site"]

    status, info, _ = probe(session, tenant, wd, site)
    if status == "ok":
        return name, src, "ok", info
    if status == "rate_limited":
        # Don't thrash Workday when already throttled — keep config for next run.
        return name, src, "keep_rate_limited", info

    original_was_bad = status in {"bad", "html_wall", "error"}

    wds = [wd] + [f"wd{i}" for i in range(1, 6) if f"wd{i}" != wd]
    sites = site_guesses(name, site)
    for w in wds[:2]:
        for d in discover_site(session, tenant, w):
            if d not in sites:
                sites.insert(0, d)

    for w in wds:
        for s in sites:
            st, info2, _ = probe(session, tenant, w, s)
            if st == "ok":
                fixed = dict(src)
                fixed["wd"] = w
                fixed["site"] = s
                return name, fixed, "fixed", info2

    # Original CXS was definitively broken and no alternate worked.
    if original_was_bad:
        return name, src, "dead", info
    return name, src, "keep_rate_limited", info


def linkedin_guess(name: str) -> dict:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return {
        "type": "linkedin",
        "url": f"https://www.linkedin.com/company/{slug}/jobs",
    }


def main() -> int:
    data = yaml.safe_load(COMPANIES.read_text())
    items = [
        (c["name"], s)
        for c in data["companies"]
        for s in c.get("sources", [])
        if s.get("type") == "workday"
    ]
    print(f"Probing {len(items)} Workday sources...", flush=True)

    results: dict[str, tuple[dict, str, object]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i, (name, src, status, info) in enumerate(pool.map(repair_one, items), 1):
            results[name] = (src, status, info)
            if status != "ok" or i % 25 == 0:
                print(f"[{i}/{len(items)}] {status:18} {name}: {info}", flush=True)

    counts = {
        "ok": 0,
        "fixed": 0,
        "keep_rate_limited": 0,
        "dead_replaced": 0,
        "dead_removed_company": 0,
    }
    by_name = {c["name"]: c for c in data["companies"]}

    for name, (src, status, info) in results.items():
        company = by_name[name]
        if status == "ok":
            counts["ok"] += 1
            continue
        if status == "fixed":
            counts["fixed"] += 1
            company["sources"] = [
                src if s.get("type") == "workday" else s for s in company["sources"]
            ]
            print(f"FIXED {name} -> wd={src['wd']} site={src['site']}", flush=True)
            continue
        if status == "keep_rate_limited":
            counts["keep_rate_limited"] += 1
            continue

        # Confirmed dead Workday CXS — replace with fallback if possible.
        counts["dead_replaced"] += 1
        others = [s for s in company["sources"] if s.get("type") != "workday"]
        portal = CAREER_PORTAL_FALLBACKS.get(name)
        if portal:
            others.append({"type": "career_portal", "url": portal})
            print(f"FALLBACK career_portal {name}", flush=True)
        elif not others:
            others.append(linkedin_guess(name))
            print(f"FALLBACK linkedin {name}", flush=True)
        company["sources"] = others

    before = len(data["companies"])
    data["companies"] = [c for c in data["companies"] if c.get("sources")]
    counts["dead_removed_company"] = before - len(data["companies"])
    counts["total_companies_now"] = len(data["companies"])
    counts["workday_remaining"] = sum(
        1
        for c in data["companies"]
        for s in c.get("sources", [])
        if s.get("type") == "workday"
    )

    COMPANIES.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    print("\nSUMMARY", json.dumps(counts, indent=2), flush=True)
    (ROOT / "data" / "workday_repair_summary.json").write_text(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
