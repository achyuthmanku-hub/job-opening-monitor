import re
from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse


def _normalize_key_part(text: str) -> str:
    lowered = (text or "").lower()
    lowered = lowered.replace("/", " ").replace("&", " ")
    lowered = re.sub(r"[-_.,+]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _canonical_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url.strip())
    return urlunparse(
        (
            (parsed.scheme or "https").lower(),
            (parsed.netloc or "").lower(),
            parsed.path.rstrip("/") or "/",
            "",
            "",
            "",
        )
    )


@dataclass(frozen=True)
class JobPosting:
    company: str
    title: str
    url: str
    source: str
    location: str = ""
    posted_at: str = ""

    @property
    def id(self) -> str:
        """Stable URL identity — query/fragment stripped so tracking params
        do not create phantom-new alerts on the next run."""
        return f"{self.source}:{_canonical_url(self.url)}"

    @property
    def content_key(self) -> str:
        """Cross-source identity: same role at the same company/location is one job
        whether Greenhouse or LinkedIn surfaced it."""
        return "|".join(
            (
                _normalize_key_part(self.company),
                _normalize_key_part(self.title),
                _normalize_key_part(self.location),
            )
        )
