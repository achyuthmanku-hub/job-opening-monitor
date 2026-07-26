#!/usr/bin/env bash
# Install a monthly launchd job that repairs dead Greenhouse/Ashby/Workday boards.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$PROJECT_DIR/.venv/bin/python}"
PLIST_NAME="com.jobopeningmonitor.repair"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_NAME}.plist"
# Day 1 of each month at 08:00 local time.
DAY="${1:-1}"
HOUR="${2:-8}"

mkdir -p "$PROJECT_DIR/data"

cat > "$PROJECT_DIR/scripts/run_board_repair.sh" <<EOS
#!/usr/bin/env bash
set -euo pipefail
cd "${PROJECT_DIR}"
source .venv/bin/activate
echo "==== \$(date -u +%Y-%m-%dT%H:%M:%SZ) ATS board repair ===="
python scripts/repair_ats_boards.py
echo "==== \$(date -u +%Y-%m-%dT%H:%M:%SZ) Workday repair ===="
python scripts/repair_workday_sources.py
echo "==== repair finished ===="
EOS
chmod +x "$PROJECT_DIR/scripts/run_board_repair.sh"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${PLIST_NAME}</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>${PROJECT_DIR}/scripts/run_board_repair.sh</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${PROJECT_DIR}</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Day</key>
        <integer>${DAY}</integer>
        <key>Hour</key>
        <integer>${HOUR}</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>${PROJECT_DIR}/data/repair.log</string>
    <key>StandardErrorPath</key>
    <string>${PROJECT_DIR}/data/repair.error.log</string>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

echo "Installed monthly board-repair agent: $PLIST_PATH"
echo "Runs on day ${DAY} of each month at ${HOUR}:00."
echo "Logs: ${PROJECT_DIR}/data/repair.log"
echo "Manual run: ${PROJECT_DIR}/scripts/run_board_repair.sh"
