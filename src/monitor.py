import json
import logging
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional

from .config import DATA_DIR, load_settings
from .filters import job_matches_filters
from .models import JobPosting
from .notifier import send_email
from .notifier.alert_service import AlertServiceError, alert_service_url, dispatch_alerts
from .scrapers import SCRAPERS
from .store import JobStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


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
    jobs_new: int = 0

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


def run(dry_run: bool = False, seed: bool = False) -> int:
    settings = load_settings()
    store = JobStore(DATA_DIR / "seen_jobs.db")
    summary = RunSummary(started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    run_started = time.monotonic()
    logger.info("Job monitor started.")
    exp_max = int(settings.get("experience_max_years", 5))
    if settings.get("experience_filter_enabled", True):
        logger.info(
            "Experience filter active: %d–%d years (skips staff+/interns; Senior SWE OK if in band).",
            int(settings.get("experience_min_years", 1)),
            exp_max,
        )

    try:
        fetched = fetch_all_jobs(settings, summary)
        logger.info("Fetched %d total job posting(s) from all sources.", len(fetched))

        matching = [job for job in fetched if job_matches_filters(job, settings)]
        excluded = len(fetched) - len(matching)
        summary.jobs_matched = len(matching)
        logger.info(
            "Matched %d job(s) after US / role / posting-time / experience (%d-%d yrs) filters "
            "(%d excluded).",
            len(matching),
            int(settings.get("experience_min_years", 1)),
            exp_max,
            excluded,
        )
        new_jobs = [job for job in matching if store.is_new(job)]
        summary.jobs_new = len(new_jobs)

        if not new_jobs:
            logger.info("No new job postings found.")
            return 0

        logger.info("Found %d new job posting(s).", len(new_jobs))

        if dry_run:
            for job in new_jobs:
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
        summary.duration_seconds = round(time.monotonic() - run_started, 1)
        _report_summary(summary)


def _report_summary(summary: RunSummary) -> None:
    logger.info(
        "Run summary: %d/%d sources ok (%.1f%%), %d jobs fetched, %d matched, %d new, %.1fs.",
        summary.sources_ok,
        summary.sources_total,
        summary.source_success_rate,
        summary.jobs_fetched,
        summary.jobs_matched,
        summary.jobs_new,
        summary.duration_seconds,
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
