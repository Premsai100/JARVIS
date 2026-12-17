#!/bin/bash
# Stop Freefall buddy from starting at login (and stop the copy it started).
PLIST="$HOME/Library/LaunchAgents/com.freefall.buddy.plist"
if [ -f "$PLIST" ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  rm "$PLIST"; echo "Removed: $PLIST"
else
  echo "Not set to start at login."
fi
