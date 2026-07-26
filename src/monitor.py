import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional

from .config import DATA_DIR, load_settings
from .filters import (
    description_suggests_non_us,
    is_ambiguous_multi_location,
    job_matches_filters,
    matches_experience,
)
from .models import JobPosting
from .notifier import send_email
from .notifier.alert_service import AlertServiceError, alert_service_url, dispatch_alerts
from .scrapers import SCRAPERS
from .scrapers.jd_cache import JobDescriptionCache
from .scrapers.job_description import fetch_job_description
from .store import JobStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

_JD_FETCH_WORKERS = 8
_LOW_SOURCE_SUCCESS_PCT = 85.0


@dataclass
class RunSummary:
    """Operational numbers for one monitor run, persisted for later inspection."""

    started_at: str = ""
    duration_seconds: float = 0.0
    sources_total: int = 0
    sources_ok: int = 0
    sources_failed: int = 0
    failed_sources: list[str] = field(default_factory=list)
    jobs_fetched: int = 0
    jobs_matched: int = 0
    jobs_rejected_by_jd: int = 0
    jobs_rejected_by_location_jd: int = 0
    jobs_new: int = 0
    jd_cache_hits: int = 0
    jd_fetches: int = 0

    @property
    def source_success_rate(self) -> float:
        if self.sources_total == 0:
            return 0.0
        return round(100.0 * self.sources_ok / self.sources_total, 1)

    def write(self, path) -> None:
        payload = asdict(self)
        payload["source_success_rate_pct"] = self.source_success_rate
        path.write_text(json.dumps(payload, indent=2) + "\n")


def fetch_all_jobs(settings: dict, summary: Optional[RunSummary] = None) -> list[JobPosting]:
    all_jobs: list[JobPosting] = []

    for company_cfg in settings["companies"]:
        company_name = company_cfg["name"]
        for source in company_cfg.get("sources", []):
            source_type = source.get("type")
            scraper = SCRAPERS.get(source_type)
            if not scraper:
                logger.warning("Unknown source type %s for %s", source_type, company_name)
                continue

            if summary:
                summary.sources_total += 1
            try:
                jobs = scraper(company_name, source, settings)
                logger.info(
                    "Fetched %d jobs from %s (%s)",
                    len(jobs),
                    company_name,
                    source_type,
                )
                all_jobs.extend(jobs)
                if summary:
                    summary.sources_ok += 1
            except Exception:
                logger.exception(
                    "Failed to fetch %s for %s",
                    source_type,
                    company_name,
                )
                if summary:
                    summary.sources_failed += 1
                    summary.failed_sources.append(f"{company_name} ({source_type})")

    if summary:
        summary.jobs_fetched = len(all_jobs)
    return all_jobs


def _apply_jd_enrichment(
    candidates: list[JobPosting],
    settings: dict,
    *,
    cache: Optional[JobDescriptionCache] = None,
    summary: Optional[RunSummary] = None,
) -> list[JobPosting]:
    """Refine candidates using JD text: experience band + ambiguous locations."""
    if not candidates:
        return candidates

    experience_on = settings.get("experience_filter_enabled", True)
    min_years = int(settings.get("experience_min_years", 0))
    max_years = int(settings.get("experience_max_years", 5))

    # Skip network entirely when nothing in this batch needs JD text.
    if not experience_on and not any(is_ambiguous_multi_location(j) for j in candidates):
        return candidates

    kept: list[JobPosting] = []
    rejected_exp = 0
    rejected_loc = 0
    cache_hits = 0
    fetches = 0

    def _check(job: JobPosting) -> tuple[JobPosting, bool, str, bool]:
        needs_location = is_ambiguous_multi_location(job)
        if not experience_on and not needs_location:
            return job, True, "", True

        had_cache = cache is not None and cache.get(job.url) is not None
        description = fetch_job_description(job, settings, cache=cache)

        if needs_location and description_suggests_non_us(description):
            return job, False, "location", had_cache
        if experience_on and not matches_experience(
            job,
            min_years=min_years,
            max_years=max_years,
            extra_text=description,
        ):
            return job, False, "experience", had_cache
        return job, True, "", had_cache

    logger.info(
        "Enriching %d candidate(s) with job descriptions (experience + location)…",
        len(candidates),
    )
    with ThreadPoolExecutor(max_workers=_JD_FETCH_WORKERS) as pool:
        futures = [pool.submit(_check, job) for job in candidates]
        for future in as_completed(futures):
            job, ok, reason, had_cache = future.result()
            if had_cache:
                cache_hits += 1
            else:
                fetches += 1
            if ok:
                kept.append(job)
            elif reason == "location":
                rejected_loc += 1
            else:
                rejected_exp += 1

    kept_ids = {job.id for job in kept}
    ordered = [job for job in candidates if job.id in kept_ids]
    if summary is not None:
        summary.jobs_rejected_by_jd = rejected_exp
        summary.jobs_rejected_by_location_jd = rejected_loc
        summary.jd_cache_hits = cache_hits
        summary.jd_fetches = fetches
    if rejected_exp or rejected_loc:
        logger.info(
            "JD enrichment rejected %d by experience and %d by non-US location "
            "(%d cache hits, %d fetches).",
            rejected_exp,
            rejected_loc,
            cache_hits,
            fetches,
        )
    return ordered


# Backward-compatible name used by tests.
def _apply_jd_experience_filter(
    candidates: list[JobPosting],
    settings: dict,
    summary: Optional[RunSummary] = None,
) -> list[JobPosting]:
    return _apply_jd_enrichment(candidates, settings, summary=summary)


def run(dry_run: bool = False, seed: bool = False) -> int:
    settings = load_settings()
    store = JobStore(DATA_DIR / "seen_jobs.db")
    jd_cache = JobDescriptionCache(DATA_DIR / "jd_cache.db")
    summary = RunSummary(started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    run_started = time.monotonic()
    logger.info("Job monitor started.")
    exp_max = int(settings.get("experience_max_years", 5))
    if settings.get("experience_filter_enabled", True):
        logger.info(
            "Experience filter active: %d–%d years (title + JD text; skips staff+/interns).",
            int(settings.get("experience_min_years", 1)),
            exp_max,
        )

    try:
        fetched = fetch_all_jobs(settings, summary)
        logger.info("Fetched %d total job posting(s) from all sources.", len(fetched))

        candidates = [job for job in fetched if job_matches_filters(job, settings)]
        logger.info(
            "Matched %d job(s) after US / role / posting-time / title filters (%d excluded).",
            len(candidates),
            len(fetched) - len(candidates),
        )

        # Only enrich jobs we might alert on (or seed). Already-seen roles skip JD I/O.
        if seed:
            to_enrich = candidates
        else:
            to_enrich = [job for job in candidates if store.is_new(job)]
            skipped = len(candidates) - len(to_enrich)
            if skipped:
                logger.info("Skipping JD enrichment for %d already-seen posting(s).", skipped)

        matching = _apply_jd_enrichment(to_enrich, settings, cache=jd_cache, summary=summary)
        summary.jobs_matched = len(matching)
        logger.info(
            "Matched %d job(s) after JD enrichment (%d-%d yrs).",
            len(matching),
            int(settings.get("experience_min_years", 1)),
            exp_max,
        )
        new_jobs = matching if seed else [job for job in matching if store.is_new(job)]
        summary.jobs_new = 0 if seed else len(new_jobs)

        if not seed and not new_jobs:
            logger.info("No new job postings found.")
            return 0

        if not seed and len(new_jobs) >= 50:
            logger.warning(
                "About to notify on %d new jobs. If this is a first run, prefer "
                "`python run.py --seed` once to avoid an inbox flood.",
                len(new_jobs),
            )

        logger.info("Found %d new job posting(s).", len(new_jobs) if not seed else len(matching))

        if dry_run:
            for job in new_jobs if not seed else matching:
                print(f"[NEW] {job.company} — {job.title}\n       {job.url}")
            return 0

        if seed:
            for job in matching:
                store.mark_seen(job)
            logger.info("Seeded database with %d job(s); no email sent.", len(matching))
            return 0

        _deliver(new_jobs, settings)
        for job in new_jobs:
            store.mark_seen(job)

        logger.info("Notification sent for %d job(s).", len(new_jobs))
        return 0
    finally:
        store.close()
        jd_cache.close()
        summary.duration_seconds = round(time.monotonic() - run_started, 1)
        _report_summary(summary)


def _report_summary(summary: RunSummary) -> None:
    logger.info(
        "Run summary: %d/%d sources ok (%.1f%%), %d jobs fetched, %d matched "
        "(%d JD-exp rejected, %d JD-location rejected), %d new, "
        "%d JD cache hits / %d fetches, %.1fs.",
        summary.sources_ok,
        summary.sources_total,
        summary.source_success_rate,
        summary.jobs_fetched,
        summary.jobs_matched,
        summary.jobs_rejected_by_jd,
        summary.jobs_rejected_by_location_jd,
        summary.jobs_new,
        summary.jd_cache_hits,
        summary.jd_fetches,
        summary.duration_seconds,
    )
    if summary.sources_total and summary.source_success_rate < _LOW_SOURCE_SUCCESS_PCT:
        logger.warning(
            "Source success rate %.1f%% is below %.0f%%. Re-run board repair: "
            "`python scripts/repair_ats_boards.py` and "
            "`python scripts/repair_workday_sources.py`.",
            summary.source_success_rate,
            _LOW_SOURCE_SUCCESS_PCT,
        )
    if summary.failed_sources:
        logger.info("Failed sources: %s", ", ".join(summary.failed_sources[:20]))
    try:
        summary.write(DATA_DIR / "last_run_summary.json")
    except OSError:
        logger.warning("Could not persist run summary.", exc_info=True)


def _deliver(jobs: list[JobPosting], settings: dict) -> None:
    """Send via the alert service when configured, otherwise SMTP directly.

    The alert service deduplicates across runs; falling back to SMTP keeps the
    monitor usable as a standalone script with no extra infrastructure.
    """
    smtp = settings["smtp"]
    if alert_service_url():
        try:
            dispatch_alerts(jobs, smtp["notify_email"])
            return
        except AlertServiceError as exc:
            logger.warning("Alert service unavailable, falling back to SMTP: %s", exc)

    send_email(jobs, smtp)


def main() -> None:
    dry_run = "--dry-run" in sys.argv
    seed = "--seed" in sys.argv
    raise SystemExit(run(dry_run=dry_run, seed=seed))
