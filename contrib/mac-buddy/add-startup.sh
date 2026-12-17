#!/bin/bash
# Start Freefall buddy when you log in (a launch agent). Undo with remove-startup.sh.
# Started this way, macOS asks permissions for Python itself, not your terminal: if buddy does not
# hear you or see the screen after login, add the Python path printed below under System Settings >
# Privacy & Security (Microphone, Screen Recording, Accessibility, Input Monitoring).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.freefall.buddy.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.freefall.buddy</string>
  <key>ProgramArguments</key>
  <array>
    <string>$ROOT/venv/bin/python</string><string>-I</string>
    <string>$ROOT/buddy.py</string><string>--live</string><string>--quiet</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$ROOT/buddy.log</string>
  <key>StandardErrorPath</key><string>$ROOT/buddy.log</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Added to login: $PLIST (started now too; log: $ROOT/buddy.log)"
echo "Python to allow in Privacy & Security: $("$ROOT/venv/bin/python" -c 'import os,sys; print(os.path.realpath(sys.executable))')"
