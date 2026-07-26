"""Fetch full job description text for a posting, by ATS when possible."""

import logging
import re
from html import unescape
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..models import JobPosting
from .rate_limit import http_get, http_post

logger = logging.getLogger(__name__)

MAX_DESCRIPTION_CHARS = 12_000


def _strip_html(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    return unescape(re.sub(r"\n{3,}", "\n\n", text))


def _fetch_greenhouse_description(url: str, settings: dict) -> str:
    job_match = re.search(r"greenhouse\.io/[^/]+/jobs/(\d+)", url, re.I)
    board_match = re.search(r"boards\.greenhouse\.io/([^/]+)/", url, re.I)
    if not job_match or not board_match:
        return ""

    api_url = (
        f"https://boards-api.greenhouse.io/v1/boards/"
        f"{board_match.group(1)}/jobs/{job_match.group(1)}"
    )
    payload = http_get(api_url, settings).json()
    content = payload.get("content", "")
    return _strip_html(content) if content else payload.get("title", "")


ASHBY_QUERY = """
query JobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) {
  jobPosting(
    organizationHostedJobsPageName: $organizationHostedJobsPageName
    jobPostingId: $jobPostingId
  ) {
    title
    descriptionHtml
  }
}
"""


def _fetch_ashby_description(url: str, settings: dict) -> str:
    parts = [part for part in urlparse(url).path.split("/") if part]
    if len(parts) < 2:
        return ""

    response = http_post(
        "https://jobs.ashbyhq.com/api/non-user-graphql",
        settings,
        headers={"Content-Type": "application/json"},
        json={
            "operationName": "JobPosting",
            "variables": {
                "organizationHostedJobsPageName": parts[0],
                "jobPostingId": parts[-1],
            },
            "query": ASHBY_QUERY,
        },
    )
    posting = (response.json().get("data") or {}).get("jobPosting") or {}
    html = posting.get("descriptionHtml", "")
    return _strip_html(html) if html else posting.get("title", "")


def _fetch_html_description(url: str, settings: dict) -> str:
    return _strip_html(http_get(url, settings).text)


def fetch_job_description(job: JobPosting, settings: dict, cache=None) -> str:
    """Return description text, falling back to title/location on failure.

    When ``cache`` is provided, responses are stored by URL for seven days so
    the daily enricher does not re-hit ATS APIs for the same posting.
    """
    cache_key = (job.url or "").strip()
    if cache is not None and cache_key:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    url = (job.url or "").lower()
    text = ""
    try:
        if "greenhouse.io" in url:
            text = _fetch_greenhouse_description(job.url, settings)
        elif "ashbyhq.com" in url:
            text = _fetch_ashby_description(job.url, settings)
        else:
            text = _fetch_html_description(job.url, settings)
        text = (text or "")[:MAX_DESCRIPTION_CHARS]
    except Exception as exc:  # noqa: BLE001 - enrichment must never break a scan
        logger.warning("Could not fetch description for %s (%s): %s", job.title, job.url, exc)
        text = f"{job.title}\n{job.location}".strip()

    if not text:
        text = f"{job.title}\n{job.location}".strip()
    if cache is not None and cache_key and text:
        cache.put(cache_key, text)
    return text
