import re
from datetime import datetime, timezone
from typing import Optional

from ..models import JobPosting

US_STATE_CODES = {
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
    "DC",
}

# Substring markers — longer phrases first so we never depend on fragile comma forms.
NON_US_MARKERS = (
    "united kingdom",
    "great britain",
    "northern ireland",
    "england",
    "scotland",
    "wales",
    "canada",
    "india",
    "germany",
    "ireland",
    "singapore",
    "australia",
    "japan",
    "china",
    "mexico",
    "brazil",
    "france",
    "spain",
    "italy",
    "netherlands",
    "poland",
    "israel",
    "korea",
    "taiwan",
    "hong kong",
    "emea",
    "apac",
    "latam",
    "europe",
)

# Short country codes and UK cities that job boards omit the country for.
# Word-boundary matching so "uk" does not collide with unrelated tokens.
NON_US_CODE_PATTERN = re.compile(
    r"\b("
    r"uk|gb|eu|"
    r"london|edinburgh|glasgow|belfast|cardiff|leeds|manchester|"
    r"birmingham|bristol|cambridge|oxford|reading|"
    r"toronto|vancouver|montreal|ottawa|"
    r"bangalore|bengaluru|hyderabad|mumbai|chennai|pune|delhi|"
    r"berlin|munich|frankfurt|amsterdam|dublin|paris|"
    r"sydney|melbourne|singapore|tokyo"
    r")\b",
    re.IGNORECASE,
)


def _normalize_title(text: str) -> str:
    """Lowercase and collapse punctuation so hyphen/slash variants still match."""
    lowered = (text or "").lower()
    lowered = lowered.replace("/", " ").replace("&", " ")
    lowered = re.sub(r"[-_.,+]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def _title_contains(title: str, title_joined: str, needle: str) -> bool:
    if not needle:
        return False
    if needle in title:
        return True
    if needle.replace(" ", "") in title_joined:
        return True
    return bool(needle.endswith(" engineer") and f"{needle}ing" in title)


def matches_role(
    job: JobPosting,
    keywords: list[str],
    exclude_keywords: Optional[list[str]] = None,
) -> bool:
    """Case-insensitive title match with light normalization.

    Handles the spelling variants ATS boards use for the same role:
    ``full-stack`` / ``full stack``, ``back-end`` / ``backend``, and
    ``software engineer`` / ``software engineering``.

    Exclude keywords win: ``Software Engineer, Machine Learning`` is rejected
    when ``machine learning`` is in the exclude list even though the positive
    keyword ``software engineer`` matches.
    """
    title = _normalize_title(job.title)
    title_joined = title.replace(" ", "")

    for keyword in exclude_keywords or []:
        if _title_contains(title, title_joined, _normalize_title(keyword)):
            return False

    if not keywords:
        return True

    return any(
        _title_contains(title, title_joined, _normalize_title(keyword)) for keyword in keywords
    )


def is_us_location(job: JobPosting) -> bool:
    # Some career portals (e.g. Expedia) put location in the title, not location field.
    location = f"{job.location or ''} {job.title or ''}".strip()
    if not location:
        return False

    lower = location.lower()

    # Positive US signals first — so "London, KY" / "Cambridge, MA" stay US
    # even though those city names also appear in the UK.
    if any(token in lower for token in ("united states", "usa", "u.s.a", "u.s.", "america")):
        return True

    if re.search(r"\bremote\b.*\bus\b", lower) or re.search(r"\bus\b.*\bremote\b", lower):
        return True

    state_match = re.search(r",\s*([A-Z]{2})(?:\s|,|$)", location)
    if state_match and state_match.group(1) in US_STATE_CODES:
        return True

    if re.search(r"\bUS\b", location):
        return True

    # Explicit non-US countries / cities — including bare "UK" and "London"
    # which the old comma-only markers missed.
    if any(marker in lower for marker in NON_US_MARKERS):
        return False
    if NON_US_CODE_PATTERN.search(lower):
        return False

    # Workday multi-site placeholder ("3 Locations") — no country given.
    # Allow through only when no non-US marker was present above; otherwise
    # nearly every multi-office US Workday role is dropped.
    return bool(re.search(r"\b\d+\s+locations?\b", lower) or "multiple locations" in lower)


def _hours_since_posted(posted_at: str, now: datetime) -> Optional[float]:
    if not posted_at or not str(posted_at).strip():
        return None

    text = str(posted_at).strip()

    if text.isdigit():
        timestamp = float(text)
        # Some boards report epoch milliseconds rather than seconds.
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        posted = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        return (now - posted).total_seconds() / 3600

    try:
        posted = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        return (now - posted.astimezone(timezone.utc)).total_seconds() / 3600
    except ValueError:
        pass

    lower = text.lower()

    hour_match = re.search(r"(\d+)\s*hours?\s*ago", lower)
    if hour_match:
        return float(hour_match.group(1))

    minute_match = re.search(r"(\d+)\s*minutes?\s*ago", lower)
    if minute_match:
        return float(minute_match.group(1)) / 60

    day_match = re.search(r"(\d+)\s*days?\s*ago", lower)
    if day_match:
        return float(day_match.group(1)) * 24

    if "30+" in lower and "day" in lower:
        return 30 * 24

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None

    if "today" in lower:
        # Workday day-granularity: treat as ~12 hours old so it stays in-window.
        return 12.0

    if "yesterday" in lower:
        return 24.0

    return None


def is_ambiguous_multi_location(job: JobPosting) -> bool:
    """True when Workday-style placeholders hide the country.

    These pass the cheap US filter so we do not drop every multi-office US role,
    but the JD enricher must confirm the body is not clearly non-US.
    """
    location = f"{job.location or ''} {job.title or ''}".strip()
    if not location:
        return False
    lower = location.lower()
    if any(token in lower for token in ("united states", "usa", "u.s.a", "u.s.", "america")):
        return False
    if re.search(r",\s*([A-Z]{2})(?:\s|,|$)", location):
        return False
    if re.search(r"\bUS\b", location):
        return False
    return bool(re.search(r"\b\d+\s+locations?\b", lower) or "multiple locations" in lower)


def description_suggests_non_us(text: str) -> bool:
    """True when JD body names a non-US country/city clearly enough to reject."""
    if not text:
        return False
    lower = text.lower()
    if any(token in lower for token in ("united states", "usa", "u.s.a", "u.s.")):
        # Mixed US+UK postings still keep; prefer recall for dual-listed roles.
        return False
    if any(marker in lower for marker in NON_US_MARKERS):
        return True
    return bool(NON_US_CODE_PATTERN.search(lower))


def _source_family(source: str) -> str:
    """greenhouse:stripe → greenhouse; career_portal → career_portal."""
    return (source or "").split(":", 1)[0].strip().lower()


def matches_posted_window(
    job: JobPosting,
    min_hours: float,
    max_hours: float,
    now: Optional[datetime] = None,
    *,
    allow_missing_posted_time: bool = False,
    missing_posted_time_sources: Optional[list[str]] = None,
) -> bool:
    now = now or datetime.now(timezone.utc)
    hours = _hours_since_posted(job.posted_at, now)
    if hours is None:
        if not allow_missing_posted_time:
            return False
        # When a source allow-list is configured, undated postings only pass
        # for ATS types that genuinely omit dates (Ashby, career portals, …).
        # Greenhouse/Workday always emit a date — missing means stale/unknown.
        if missing_posted_time_sources is None:
            return True
        allowed = {_source_family(s) for s in missing_posted_time_sources}
        return _source_family(job.source) in allowed
    return min_hours <= hours <= max_hours


# Hard-block only heavy senior/staff+. "Senior Software Engineer" is allowed when
# JD years still fall in the configured 1–5 band (common for early-mid roles).
STAFF_PLUS_TITLE_PATTERN = re.compile(
    r"\b("
    r"staff|principal|architect|distinguished|director|"
    r"manager|management|head of|vp|vice president|"
    r"lead engineer|tech lead|team lead|engineering lead|"
    r"software engineer iii|software engineer iv|engineer iii|engineer iv|"
    r"sde iii|sde iv|level 5|level 6|level 7|l5|l6|l7|l8"
    r")\b",
    re.IGNORECASE,
)

# Backward-compatible alias used by older call sites / tests.
SENIOR_TITLE_PATTERN = STAFF_PLUS_TITLE_PATTERN

ENTRY_TITLE_PATTERN = re.compile(
    r"\b("
    r"junior|jr\.?|entry[- ]level|associate|new grad|new graduate|"
    r"early career|graduate|software engineer i\b|engineer i\b|sde i\b|"
    r"software developer i\b|level 1|level 2|l3|l4"
    r")\b",
    re.IGNORECASE,
)

INTERN_TITLE_PATTERN = re.compile(r"\b(intern|internship)\b", re.IGNORECASE)

MIN_YEARS_PATTERNS = (
    re.compile(
        r"(?:minimum|min\.?|at least|no less than|not less than)\s*(?:of\s*)?(\d+)\+?\s*years?",
        re.I,
    ),
    re.compile(r"(?:requires?|must have|looking for)\s+(\d+)\+?\s*years?", re.I),
    re.compile(r"(\d+)\s*or\s*more\s*years?", re.I),
    re.compile(r"(\d+)\+\s*years?", re.I),
    re.compile(r"(\d+)\+\s*years?(?:\s+of)?\s+(?:experience|exp|professional)", re.I),
    re.compile(r"(\d+)\s*[-–to]+\s*(\d+)\+?\s*years?", re.I),
    re.compile(r"(\d+)\s*years?\s+(?:of\s+)?(?:professional\s+)?(?:experience|exp)", re.I),
    re.compile(r"(\d+)\s*years?\s*(?:minimum|min\.?|or more|and above)", re.I),
)


def _experience_text(job: JobPosting, extra_text: str = "") -> str:
    return f"{job.title or ''}\n{job.location or ''}\n{extra_text}".strip()


def _minimum_years_required(text: str) -> Optional[int]:
    lower = text.lower()
    minimums: list[int] = []

    for pattern in MIN_YEARS_PATTERNS:
        for match in pattern.finditer(lower):
            groups = [g for g in match.groups() if g is not None]
            if not groups:
                continue
            minimums.append(int(groups[0]))

    return max(minimums) if minimums else None


def matches_experience(
    job: JobPosting,
    *,
    min_years: int = 1,
    max_years: int = 5,
    extra_text: str = "",
) -> bool:
    """Keep roles targeting about 1–5 years; allow Senior SWE, skip staff+/interns."""
    text = _experience_text(job, extra_text)
    title = job.title or ""

    if INTERN_TITLE_PATTERN.search(title):
        return False

    if STAFF_PLUS_TITLE_PATTERN.search(title):
        return False

    if ENTRY_TITLE_PATTERN.search(title):
        # Junior / new-grad titles are in-band for early career even if years omitted.
        return True

    required_min = _minimum_years_required(text)
    if required_min is not None:
        if required_min < min_years:
            return False
        if required_min > max_years:
            return False

    return True


def job_matches_filters(
    job: JobPosting,
    settings: dict,
    now: Optional[datetime] = None,
    *,
    description: str = "",
) -> bool:
    """Apply location / role / recency / experience filters.

    Pass ``description`` when the full JD is available so year-band checks
    can read "8+ years required" instead of guessing from the title alone.
    """
    if settings.get("us_only", True) and not is_us_location(job):
        return False
    if not matches_role(
        job,
        settings.get("keywords", []),
        exclude_keywords=settings.get("exclude_keywords", []),
    ):
        return False
    if settings.get("experience_filter_enabled", True) and not matches_experience(
        job,
        min_years=int(settings.get("experience_min_years", 0)),
        max_years=int(settings.get("experience_max_years", 5)),
        extra_text=description,
    ):
        return False
    return matches_posted_window(
        job,
        settings.get("posted_min_hours", 1),
        settings.get("posted_max_hours", 5),
        now=now,
        allow_missing_posted_time=settings.get("allow_missing_posted_time", False),
        missing_posted_time_sources=settings.get("missing_posted_time_sources"),
    )
