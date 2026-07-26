#!/usr/bin/env bash
# Install the daily job monitor scheduler and the monthly board-repair job.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

"$PROJECT_DIR/scripts/install_launchd.sh" daily 9
"$PROJECT_DIR/scripts/install_repair_launchd.sh" 1 8

# Remove morning/apply/daily schedulers if previously installed.
MORNING="$HOME/Library/LaunchAgents/com.jobopeningmonitor.morning.plist"
APPLY="$HOME/Library/LaunchAgents/com.jobopeningmonitor.apply.plist"
DAILY="$HOME/Library/LaunchAgents/com.jobopeningmonitor.daily.plist"
for PLIST in "$MORNING" "$APPLY" "$DAILY"; do
    if [[ -f "$PLIST" ]]; then
        launchctl unload "$PLIST" 2>/dev/null || true
        rm -f "$PLIST"
        echo "Removed legacy scheduler: $PLIST"
    fi
done

echo ""
echo "Scheduler setup complete:"
echo "  • Daily at 9:00 AM → job monitor (emails new postings)"
echo "  • Monthly day 1 at 8:00 AM → Greenhouse/Ashby/Workday board repair"
echo ""
echo "Logs: ${PROJECT_DIR}/data/monitor.log"
echo "Repair logs: ${PROJECT_DIR}/data/repair.log"
