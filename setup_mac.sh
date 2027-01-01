#!/bin/bash
# One-time setup script for macOS video editing dependencies.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "==> Checking Homebrew..."
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew not found. Install it first from https://brew.sh and re-run this script." >&2
  exit 1
fi

echo "==> Installing ffmpeg, python, and node via Homebrew (if missing)..."
brew list ffmpeg >/dev/null 2>&1 || brew install ffmpeg
brew list python >/dev/null 2>&1 || brew install python
brew list node >/dev/null 2>&1 || brew install node

echo "==> Setting up Python virtual environment (.venv)..."
PYTHON_BIN="$(command -v python3)"
if [ ! -d "$SCRIPT_DIR/.venv" ]; then
  "$PYTHON_BIN" -m venv "$SCRIPT_DIR/.venv"
fi

"$SCRIPT_DIR/.venv/bin/pip" install --upgrade pip
"$SCRIPT_DIR/.venv/bin/pip" install -r "$SCRIPT_DIR/python-moviepy/requirements.txt"

if command -v npm >/dev/null 2>&1; then
  echo "==> Installing Remotion Node dependencies..."
  (cd "$SCRIPT_DIR/remotion" && npm install)
fi

chmod +x "$SCRIPT_DIR/ffmpeg-scripts/video_tools.sh"

echo ""
echo "Setup complete!"
echo "Activate Python env anytime with: source \"$SCRIPT_DIR/.venv/bin/activate\""
