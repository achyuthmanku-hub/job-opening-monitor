from urllib.parse import quote, urlparse

from ..models import JobPosting
from .rate_limit import http_post


def _search_query(settings: dict) -> str:
    keywords = settings.get("keywords", [])
    return keywords[0] if keywords else ""


def public_job_url(host: str, site: str, external_path: str) -> str:
    """Build a clickable Workday careers URL.

    The CXS API returns ``externalPath`` like ``/job/US-Remote/Title_JR123``.
    Concatenating that onto the host 404s — the public page lives under the
    career-site slug: ``/{site}/job/...``.
    """
    host = (host or "").rstrip("/")
    path = (external_path or "").strip()
    if path.startswith("http://") or path.startswith("https://"):
        parsed = urlparse(path)
        host_from_url = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        return public_job_url(host_from_url or host, site, parsed.path or "/")
    if not path:
        return host
    if not path.startswith("/"):
        path = "/" + path
    # Encode spaces and other unsafe characters; keep path separators.
    path = quote(path, safe="/-_.~")

    site_slug = (site or "").strip().strip("/")
    if not site_slug:
        return f"{host}{path}"

    lowered = path.lower()
    site_lower = site_slug.lower()
    if lowered.startswith(f"/{site_lower}/") or lowered == f"/{site_lower}":
        return f"{host}{path}"
    if f"/{site_lower}/" in lowered:
        return f"{host}{path}"
    return f"{host}/{site_slug}{path}"


def fetch_workday(company: str, source: dict, settings: dict) -> list[JobPosting]:
    tenant = source["tenant"]
    wd = source.get("wd", "wd1")
    site = source["site"]
    max_jobs = source.get("max_jobs", 300)
    search_text = source.get("query") or _search_query(settings)
    host = f"https://{tenant}.{wd}.myworkdayjobs.com"
    url = f"{host}/wday/cxs/{tenant}/{site}/jobs"

    jobs: list[JobPosting] = []
    offset = 0
    limit = 20

    while len(jobs) < max_jobs:
        response = http_post(
            url,
            settings,
            json={
                "appliedFacets": {},
                "limit": limit,
                "offset": offset,
                "searchText": search_text,
            },
            headers={"Content-Type": "application/json"},
        )
        payload = response.json()
        postings = payload.get("jobPostings", [])
        if not postings:
            break

        for item in postings:
            external_path = item.get("externalPath", "")
            job_url = public_job_url(host, site, external_path)
            jobs.append(
                JobPosting(
                    company=company,
                    title=item.get("title", "Untitled"),
                    url=job_url,
                    source=f"workday:{tenant}/{site}",
                    location=item.get("locationsText", ""),
                    posted_at=item.get("postedOn", ""),
                )
            )

        offset += len(postings)
        total = payload.get("total", 0)
        if offset >= total or len(jobs) >= max_jobs:
            break

    return jobs[:max_jobs]
