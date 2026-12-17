"""CLI wrapper: python scripts/feedback.py (see src.feedback for details)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.feedback import main

if __name__ == "__main__":
    raise SystemExit(main())
