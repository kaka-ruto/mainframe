#!/usr/bin/env sh
set -e

# Install web-fetch (MCP server + CLI) from GitHub.
# Usage: curl -fsSL https://raw.githubusercontent.com/anywaye/web-fetch/master/install.sh | sh
#
# Prerequisite: browser-api must be installed and paired first.
# See https://github.com/anywaye/browser-api

REPO="anywaye/web-fetch"
BRANCH="${WEB_FETCH_BRANCH:-master}"
PY="${PYTHON:-python3}"

# Check browser-api is available
if ! command -v browser-api >/dev/null 2>&1; then
  echo "browser-api not found. Installing it first..."
  # Try to install browser-api
  if [ -d "$HOME/code/anywaye/browser-api" ]; then
    (cd "$HOME/code/anywaye/browser-api/relay" && go build -o "$HOME/.local/bin/browser-api" .)
  else
    echo "Please install browser-api first: https://github.com/anywaye/browser-api"
    echo "  git clone https://github.com/anywaye/browser-api ~/code/anywaye/browser-api"
    echo "  cd ~/code/anywaye/browser-api/relay && go build -o ~/.local/bin/browser-api ."
    exit 1
  fi
fi

# Check browser-api is connected
if ! browser-api status 2>/dev/null | grep -q "connected"; then
  echo ""
  echo "WARNING: browser-api is not connected. web-fetch tier 3 will not work."
  echo "  1. Load the Chrome extension (chrome://extensions -> Load unpacked)"
  echo "  2. Run: browser-api pair  (enter code in extension options)"
  echo "  3. Run: browser-api status  (verify connected)"
  echo ""
fi

# Prefer uv if available, else pipx, else pip --user.
if command -v uv >/dev/null 2>&1; then
  uv tool install "git+https://github.com/${REPO}@${BRANCH}" --force
elif command -v pipx >/dev/null 2>&1; then
  pipx install "git+https://github.com/${REPO}@${BRANCH}" --force
else
  "$PY" -m pip install --user "git+https://github.com/${REPO}@${BRANCH}"
fi

if command -v web-fetch >/dev/null 2>&1; then
  web-fetch --version 2>/dev/null || true
fi

echo "Installed web-fetch. Add it to your MCP client as:"
echo '  { "command": "web-fetch" }  (stdio)'
