"""CLI wrapper: python scripts/skill_gap.py (see src.skill_gap for details)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.skill_gap import main

if __name__ == "__main__":
    raise SystemExit(main())
