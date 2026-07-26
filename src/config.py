import os
from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

DEFAULT_USER_AGENT = "JobOpeningMonitor/1.0 (+personal job alert bot)"
TRUTHY = {"1", "true", "yes", "on"}
VALID_SOURCE_TYPES = {
    "greenhouse",
    "ashby",
    "lever",
    "workday",
    "oracle",
    "amazon",
    "smartrecruiters",
    "career_portal",
    "linkedin",
    "indeed",
    "glassdoor",
}

DEFAULT_MISSING_POSTED_TIME_SOURCES = [
    "ashby",
    "career_portal",
    "linkedin",
    "lever",
    "indeed",
    "glassdoor",
]

DEFAULT_EXCLUDE_KEYWORDS = [
    "machine learning",
    "data scientist",
    "data science",
    "qa engineer",
    "quality assurance",
    "sdet",
    "sales engineer",
    "devops",
    "site reliability",
    "sre",
    "security engineer",
    "ios engineer",
    "android engineer",
    "mobile engineer",
    "frontend engineer",
    "front end engineer",
    "front-end engineer",
]


class ConfigError(ValueError):
    """Raised when config.yaml or companies.yaml contain invalid values."""


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path.name}. Copy {path.stem}.example{path.suffix} and customize it."
        )
    with path.open() as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} must contain a YAML mapping at the top level.")
    return data


def _parse_year_value(value: Any, default: int) -> int:
    """Accept 3, "3", "3+", or "1-5" (takes the upper bound)."""
    if value is None:
        return default
    text = str(value).strip().rstrip("+")
    if "-" in text and not text.startswith("-"):
        text = text.split("-", 1)[1].strip().rstrip("+")
    try:
        return int(float(text))
    except ValueError as exc:
        raise ConfigError(f"Expected a number of years, got {value!r}.") from exc


def _as_bool(value: Any, default: bool) -> bool:
    """YAML may give real bools or strings like "false" — both must work."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in TRUTHY


def _as_positive_float(value: Any, default: float, *, field: str) -> float:
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field} must be a number, got {value!r}.") from exc
    if number <= 0:
        raise ConfigError(f"{field} must be greater than 0, got {number}.")
    return number


def _as_non_negative_float(value: Any, default: float, *, field: str) -> float:
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field} must be a number, got {value!r}.") from exc
    if number < 0:
        raise ConfigError(f"{field} cannot be negative, got {number}.")
    return number


def _validate_companies(companies: Any) -> list[dict]:
    if not isinstance(companies, list):
        raise ConfigError("companies.yaml must define a list under 'companies'.")

    for index, company in enumerate(companies):
        if not isinstance(company, dict) or not company.get("name"):
            raise ConfigError(f"Company #{index + 1} is missing a 'name'.")
        sources = company.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ConfigError(f"Company {company['name']!r} has no 'sources'.")
        for source in sources:
            if not isinstance(source, dict):
                raise ConfigError(f"Company {company['name']!r} has a malformed source entry.")
            source_type = source.get("type")
            if source_type not in VALID_SOURCE_TYPES:
                raise ConfigError(
                    f"Company {company['name']!r} uses unknown source type "
                    f"{source_type!r}. Valid types: {sorted(VALID_SOURCE_TYPES)}."
                )
    return companies


def _smtp_settings() -> dict:
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise ConfigError("SMTP_PORT must be an integer.") from exc

    return {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        "port": port,
        "user": os.getenv("SMTP_USER", "").strip(),
        # App passwords are often displayed in groups of four; strip the spacing.
        "password": os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip(),
        "notify_email": os.getenv("NOTIFY_EMAIL", "").strip(),
    }


def load_settings(config_path: Optional[Path] = None) -> dict:
    load_dotenv(ROOT / ".env")
    config = load_yaml(config_path or ROOT / "config.yaml")
    companies = load_yaml(ROOT / "companies.yaml")

    filters = config.get("filters") or {}
    if not isinstance(filters, dict):
        raise ConfigError("'filters' in config.yaml must be a mapping.")

    keywords = config.get("keywords") or []
    if not isinstance(keywords, list):
        raise ConfigError("'keywords' in config.yaml must be a list.")

    exclude_keywords = config.get("exclude_keywords")
    if exclude_keywords is None:
        exclude_keywords = list(DEFAULT_EXCLUDE_KEYWORDS)
    if not isinstance(exclude_keywords, list):
        raise ConfigError("'exclude_keywords' in config.yaml must be a list.")

    posted_min = _as_non_negative_float(
        filters.get("posted_min_hours"), 0.0, field="posted_min_hours"
    )
    posted_max = _as_non_negative_float(
        filters.get("posted_max_hours"), 168.0, field="posted_max_hours"
    )
    if posted_min > posted_max:
        raise ConfigError(
            f"posted_min_hours ({posted_min}) cannot exceed posted_max_hours ({posted_max})."
        )

    experience_min = _parse_year_value(filters.get("experience_min_years"), 0)
    experience_max = _parse_year_value(filters.get("experience_max_years"), 5)
    if experience_min > experience_max:
        raise ConfigError(
            f"experience_min_years ({experience_min}) cannot exceed "
            f"experience_max_years ({experience_max})."
        )

    allow_missing = _as_bool(filters.get("allow_missing_posted_time"), True)
    missing_sources = filters.get("missing_posted_time_sources")
    if missing_sources is None:
        missing_sources = list(DEFAULT_MISSING_POSTED_TIME_SOURCES) if allow_missing else []
    if not isinstance(missing_sources, list):
        raise ConfigError("'missing_posted_time_sources' must be a list of source types.")
    missing_sources = [str(s).strip().lower() for s in missing_sources if str(s).strip()]
    for source_type in missing_sources:
        if source_type not in VALID_SOURCE_TYPES:
            raise ConfigError(f"missing_posted_time_sources contains unknown type {source_type!r}.")

    return {
        "keywords": [str(k).lower() for k in keywords],
        "exclude_keywords": [str(k).lower() for k in exclude_keywords],
        "us_only": _as_bool(filters.get("us_only"), True),
        "posted_min_hours": posted_min,
        "posted_max_hours": posted_max,
        "allow_missing_posted_time": allow_missing,
        "missing_posted_time_sources": missing_sources,
        "experience_filter_enabled": _as_bool(filters.get("experience_filter_enabled"), True),
        "experience_min_years": experience_min,
        "experience_max_years": experience_max,
        "request_timeout": _as_positive_float(
            config.get("request_timeout"), 30.0, field="request_timeout"
        ),
        "user_agent": config.get("user_agent") or DEFAULT_USER_AGENT,
        "rate_limit": config.get("rate_limit") or {},
        "companies": _validate_companies(companies.get("companies", [])),
        "alerts": config.get("alerts") or {},
        "smtp": _smtp_settings(),
        "api_auth_enabled": os.getenv("API_AUTH_ENABLED", "false").strip().lower() in TRUTHY,
    }
