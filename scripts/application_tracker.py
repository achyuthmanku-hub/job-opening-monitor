"""CLI wrapper: python scripts/application_tracker.py (see src.application_tracker)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.application_tracker import main

if __name__ == "__main__":
    raise SystemExit(main())
