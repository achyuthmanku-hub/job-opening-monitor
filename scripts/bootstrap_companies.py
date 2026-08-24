#!/usr/bin/env python3
"""Rebuild companies.yaml from every pack under data/company_packs/.

companies.yaml is gitignored (local). Packs are tracked on GitHub — run this
after clone (or after pulling new packs) to assemble the full company list.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.discovery.company_store import import_pack_yaml  # noqa: E402

PACK_DIR = ROOT / "data" / "company_packs"
# Stable order: base coverage first, then expansions.
PREFERRED_ORDER = (
    "us_tech.yaml",
    "fortune500.yaml",
    "expanded_ats.yaml",
    "growth_ats.yaml",
    "fintech.yaml",
    "java_backend_platform.yaml",
    "to_1000.yaml",
)


def main() -> int:
    if not PACK_DIR.is_dir():
        print(f"No pack directory at {PACK_DIR}", file=sys.stderr)
        return 1

    ordered = [PACK_DIR / name for name in PREFERRED_ORDER if (PACK_DIR / name).exists()]
    extras = sorted(p for p in PACK_DIR.glob("*.yaml") if p not in ordered)
    packs = ordered + extras

    if not packs:
        print("No company packs found.", file=sys.stderr)
        return 1

    total_added = total_updated = 0
    last_total = 0
    for pack in packs:
        summary = import_pack_yaml(pack, merge=True)
        total_added += summary["added"]
        total_updated += summary["updated"]
        last_total = summary["total"]
        print(
            f"{pack.name}: added={summary['added']} "
            f"updated={summary['updated']} total={summary['total']}"
        )

    print(
        f"\nBootstrap complete: +{total_added} added, "
        f"{total_updated} updated, {last_total} companies in companies.yaml"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
