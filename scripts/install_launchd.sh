#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$PROJECT_DIR/.venv/bin/python}"
PLIST_NAME="com.jobopeningmonitor.agent"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_NAME}.plist"

# Usage:
#   install_launchd.sh daily [HOUR]   -> run once a day at HOUR:00 (default 9)
#   install_launchd.sh [SECONDS]      -> run every SECONDS (default 86400)
MODE="${1:-daily}"
HOUR="${2:-9}"

if [[ "$MODE" == "daily" ]]; then
    SCHEDULE_XML="    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>${HOUR}</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>"
    SCHEDULE_DESC="daily at ${HOUR}:00"
else
    SCHEDULE_XML="    <key>StartInterval</key>
    <integer>${MODE}</integer>"
    SCHEDULE_DESC="every $((MODE / 60)) minutes"
fi

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${PLIST_NAME}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${PYTHON_BIN}</string>
        <string>${PROJECT_DIR}/run.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${PROJECT_DIR}</string>
    <key>RunAtLoad</key>
    <false/>
${SCHEDULE_XML}
    <key>StandardOutPath</key>
    <string>${PROJECT_DIR}/data/monitor.log</string>
    <key>StandardErrorPath</key>
    <string>${PROJECT_DIR}/data/monitor.error.log</string>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo "Installed launchd agent: $PLIST_PATH"
echo "Runs ${SCHEDULE_DESC} for new job posting alerts."
echo "Logs: ${PROJECT_DIR}/data/monitor.log"
