#!/usr/bin/env bash
# Launch Chrome with a dedicated Chrome-Debug profile and a remote-debugging
# port so the chrome-devtools MCP can attach (see mcp/README.md).
#
# This is a SEPARATE profile, never the everyday Chrome profile: Chrome refuses
# --remote-debugging-port on its default user-data-dir. The user logs in here
# once; agents reuse those tabs, so treat this browser as sensitive.
set -eu

PORT=9222
PROFILE_DIR="$HOME/Library/Application Support/Google/Chrome-Debug"
CHROME_APP="/Applications/Google Chrome.app"

# Already listening? Report it and do not spawn a duplicate instance.
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "chrome-debug: already running on 127.0.0.1:$PORT; not launching a duplicate."
    exit 0
fi
# lsof can miss a listener without privileges; nc is a portable fallback.
if nc -z -w 1 127.0.0.1 "$PORT" >/dev/null 2>&1; then
    echo "chrome-debug: already running on 127.0.0.1:$PORT; not launching a duplicate."
    exit 0
fi

[ -d "$CHROME_APP" ] || { echo "chrome-debug: $CHROME_APP not found" >&2; exit 1; }
mkdir -p "$PROFILE_DIR"
echo "chrome-debug: no listener on 127.0.0.1:$PORT; launching Chrome-Debug profile at $PROFILE_DIR."
/usr/bin/open -na "$CHROME_APP" --args \
    "--remote-debugging-port=$PORT" \
    "--user-data-dir=$PROFILE_DIR" \
    --no-first-run
echo "chrome-debug: launch requested; chrome-devtools MCP attaches at http://127.0.0.1:$PORT."
