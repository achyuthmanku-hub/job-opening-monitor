"""Client for the Spring Boot alert-service.

Delivery lives in a separate service so that "have I already emailed this
posting?" is answered by a database with a uniqueness constraint rather than by
the scraper process, which is stateless across runs and may be retried.

When ALERT_SERVICE_URL is unset the pipeline falls back to sending SMTP directly,
so the Java service stays an optional component.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Optional

import requests

from ..models import JobPosting

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15.0


class AlertServiceError(RuntimeError):
    """Raised when the alert service is unreachable or rejects the batch."""


@dataclass(frozen=True)
class DispatchResult:
    received: int
    sent: int
    suppressed: int
    dry_run: bool

    @property
    def summary(self) -> str:
        return f"{self.sent} sent, {self.suppressed} suppressed of {self.received} received"


def alert_service_url() -> Optional[str]:
    url = os.getenv("ALERT_SERVICE_URL", "").strip()
    return url.rstrip("/") or None


def alert_service_api_key() -> str:
    """Shared secret the Java service expects in the X-API-Key header."""
    return os.getenv("ALERT_SERVICE_API_KEY", "").strip()


def _to_payload(job: JobPosting) -> dict:
    return {
        "jobKey": job.id,
        "company": job.company,
        "title": job.title,
        "url": job.url,
        "location": job.location or "",
        "source": job.source or "",
    }


def dispatch_alerts(
    jobs: list[JobPosting],
    recipient: str,
    *,
    base_url: Optional[str] = None,
    dry_run: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
) -> DispatchResult:
    """Hand a batch of postings to the alert service for deduplicated delivery."""
    base_url = (base_url or alert_service_url() or "").rstrip("/")
    if not base_url:
        raise AlertServiceError("ALERT_SERVICE_URL is not configured.")
    if not jobs:
        return DispatchResult(received=0, sent=0, suppressed=0, dry_run=dry_run)

    payload = {
        "recipient": recipient,
        "jobs": [_to_payload(job) for job in jobs],
        "dryRun": dry_run,
    }
    headers = {}
    api_key = alert_service_api_key()
    if api_key:
        headers["X-API-Key"] = api_key
    else:
        logger.warning(
            "ALERT_SERVICE_API_KEY is not set; the alert service will reject the request."
        )

    try:
        response = requests.post(
            f"{base_url}/api/v1/alerts", json=payload, headers=headers, timeout=timeout
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise AlertServiceError(f"Alert service request failed: {exc}") from exc

    body = response.json()
    result = DispatchResult(
        received=body.get("received", 0),
        sent=body.get("sent", 0),
        suppressed=body.get("suppressed", 0),
        dry_run=body.get("dryRun", dry_run),
    )
    logger.info("Alert service: %s", result.summary)
    return result
