#!/usr/bin/env bash
set -euo pipefail
cd "/Users/achyuthreddymanku/job-opening-monitor"
source .venv/bin/activate
echo "==== $(date -u +%Y-%m-%dT%H:%M:%SZ) ATS board repair ===="
python scripts/repair_ats_boards.py
echo "==== $(date -u +%Y-%m-%dT%H:%M:%SZ) Workday repair ===="
python scripts/repair_workday_sources.py
echo "==== repair finished ===="
