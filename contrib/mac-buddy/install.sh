#!/bin/bash
# Freefall buddy for macOS: installer.
#   bash install.sh                  # Sarvam speech to text (needs SARVAM_API_KEY)
#   bash install.sh --local-speech   # on-device speech to text instead (~670 MB model)
#   add --startup to start buddy whenever you log in
# Installs into ~/.freefall; settings in ~/.config/freefall/config.toml.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="${FREEFALL_ROOT:-$HOME/.freefall}"
CONFIG_DIR="${FREEFALL_CONFIG_DIR:-$HOME/.config/freefall}"
LOCAL=0; STARTUP=0
for a in "$@"; do
  case "$a" in
    --local-speech) LOCAL=1 ;;
    --startup) STARTUP=1 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done

echo "1/5 Finding Python 3.12 or 3.13..."
PY=""
for c in python3.12 python3.13 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.12 or 3.13 not found. Install it from https://www.python.org/downloads/macos/ (or: brew install python@3.12), then run this again."
  exit 1
fi
echo "    $PY"

echo "2/5 Creating the environment in $ROOT/venv ..."
mkdir -p "$ROOT"
[ -x "$ROOT/venv/bin/python" ] || "$PY" -m venv "$ROOT/venv"
VPY="$ROOT/venv/bin/python"

echo "3/5 Installing Freefall and buddy's packages (a few minutes the first time)..."
WHEEL="$(ls "$HERE"/freefall-*.whl | head -1)"
EXTRAS="voice"; [ "$LOCAL" = 1 ] && EXTRAS="voice,local-stt"
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet --force-reinstall --no-deps "$WHEEL"
"$VPY" -m pip install --quiet "$WHEEL[$EXTRAS]" "PySide6-Essentials==6.12.1" \
  "claude-agent-sdk==0.2.198" "onnxruntime==1.23.2" "numpy==2.5.5" "pyobjc-framework-EventKit==13.1"  # hands; voice ID; calendar

echo "4/5 Copying buddy and writing settings (existing settings are kept)..."
cp "$HERE"/buddy*.py "$HERE/add-startup.sh" "$HERE/remove-startup.sh" "$ROOT/"
chmod +x "$ROOT/add-startup.sh" "$ROOT/remove-startup.sh"
mkdir -p "$CONFIG_DIR"
CFG="$CONFIG_DIR/config.toml"
if [ ! -f "$CFG" ]; then
  sed "s|__RUNS__|$ROOT/runs|" "$HERE/config.example.toml" > "$CFG"
  [ "$LOCAL" = 1 ] && sed -i '' 's|stt = "sarvam:saaras:v4/codemix"|stt = "parakeet:v3"|' "$CFG"
  echo "    wrote $CFG"
else
  echo "    kept your existing $CFG"
fi
[ -f "$ROOT/app-notes.json" ] || cp "$HERE/app-notes.example.json" "$ROOT/app-notes.json"
if [ "$LOCAL" = 1 ]; then echo "    downloading the on-device speech model..."; "$VPY" -m freefall speech-model install parakeet:v3; fi

echo "5/5 Checking..."
"$VPY" -I "$ROOT/buddy.py" --selftest
[ "$STARTUP" = 1 ] && bash "$ROOT/add-startup.sh"

cat <<EOF

Installed. Next:
  1. Save your keys in the Keychain (asked once, never shown on screen):
       security add-generic-password -s freefall/ANTHROPIC_API_KEY -a freefall -w
EOF
[ "$LOCAL" = 1 ] || echo "       security add-generic-password -s freefall/SARVAM_API_KEY -a freefall -w"
cat <<EOF
  2. Give your terminal app (Terminal, iTerm...) these in System Settings > Privacy & Security:
       Microphone, Screen Recording, Accessibility, Input Monitoring. Then quit and reopen the terminal.
  3. Try it safely (dry run: plans and talks, clicks nothing):
       "$VPY" "$ROOT/buddy.py"
  4. Let it act for real (asks before risky steps):
       "$VPY" "$ROOT/buddy.py" --live
  Say "Jarvis" to wake it. Esc twice stops everything.
EOF
