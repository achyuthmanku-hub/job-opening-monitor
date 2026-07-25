import logging
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from src.config import ROOT
from src.discovery.ats_detect_url import AtsDetection, detect_ats, probe_careers_url
from src.discovery.company_store import add_company_to_yaml, import_pack_yaml, upsert_company_db
from src.discovery.url_guard import validate_public_url

logger = logging.getLogger(__name__)
PACKS_DIR = ROOT / "data" / "company_packs"


def _career_portal_fallback(url: str, company_name: Optional[str]) -> AtsDetection:
    """Used when no ATS could be identified — scrape the careers page directly."""
    return AtsDetection(
        ats_type="career_portal",
        company_name=company_name or "Unknown",
        source={"type": "career_portal", "url": url},
        careers_url=url,
        confidence="low",
    )


def discover_company(
    db: Session,
    url: str,
    *,
    company_name: Optional[str] = None,
    add_to_yaml: bool = True,
    probe: bool = True,
    settings: Optional[dict] = None,
) -> dict:
    url = validate_public_url(url)

    if probe:
        user_agent = (settings or {}).get("user_agent", "JobOpeningMonitor/1.0")
        detection = probe_careers_url(url, company_name=company_name, user_agent=user_agent)
    else:
        detection = detect_ats(url, company_name=company_name)

    if detection is None:
        detection = _career_portal_fallback(url, company_name)

    added = False
    if add_to_yaml:
        added = add_company_to_yaml(detection)

    company = upsert_company_db(db, detection)
    return {
        **detection.to_dict(),
        "added_to_yaml": added,
        "company_id": company.id,
    }


def import_company_pack(pack_name: str, *, merge: bool = True) -> dict:
    """Import a pack by filename. Rejects paths that escape PACKS_DIR."""
    candidate = Path(pack_name)
    # Backslash is not a separator on POSIX, so reject it explicitly rather
    # than letting a Windows-style path through as a single filename.
    if (
        "\\" in pack_name
        or candidate.name != pack_name
        or candidate.suffix not in {".yaml", ".yml"}
    ):
        raise ValueError(
            f"Pack must be a plain .yaml filename in {PACKS_DIR.name}/, got {pack_name!r}."
        )

    pack_path = (PACKS_DIR / candidate.name).resolve()
    if pack_path.parent != PACKS_DIR.resolve():
        raise ValueError(f"Pack {pack_name!r} is outside the company packs directory.")
    if not pack_path.exists():
        raise FileNotFoundError(f"Pack not found: {candidate.name}")

    summary = import_pack_yaml(pack_path, merge=merge)
    return {"pack": candidate.name, **summary}
