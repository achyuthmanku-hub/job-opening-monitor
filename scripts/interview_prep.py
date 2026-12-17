"""CLI wrapper: python scripts/interview_prep.py (see src.interview_prep)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.interview_prep import main

if __name__ == "__main__":
    raise SystemExit(main())
