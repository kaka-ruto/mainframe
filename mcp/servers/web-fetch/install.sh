#!/usr/bin/env sh
set -e

# Install web-fetch (MCP server + CLI) from GitHub.
# Usage: curl -fsSL https://raw.githubusercontent.com/anywaye/web-fetch/master/install.sh | sh
#
# browser-api is optional: only the JS-rendering tier needs it. The static
# fetch tiers (content negotiation, trafilatura, curl_cffi) work headless.
# See https://github.com/anywaye/browser-api

REPO="anywaye/web-fetch"
BRANCH="${WEB_FETCH_BRANCH:-master}"
PY="${PYTHON:-python3}"

# Optional: build browser-api when the source is already present, otherwise
# continue without it. Static fetch tiers do not need it.
if ! command -v browser-api >/dev/null 2>&1 && [ -d "$HOME/code/anywaye/browser-api/relay" ]; then
  (cd "$HOME/code/anywaye/browser-api/relay" && go build -o "$HOME/.local/bin/browser-api" .)
fi

if ! command -v browser-api >/dev/null 2>&1; then
  echo ""
  echo "NOTE: browser-api is not installed; JS-rendered pages will not fetch."
  echo "  Static tiers work normally. For the browser tier on a desktop machine:"
  echo "  git clone https://github.com/anywaye/browser-api ~/code/anywaye/browser-api"
  echo "  cd ~/code/anywaye/browser-api/relay && go build -o ~/.local/bin/browser-api ."
  echo ""
elif ! browser-api status 2>/dev/null | grep -q "connected"; then
  echo ""
  echo "NOTE: browser-api is not paired; the JS-rendering tier will not work."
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
