#!/usr/bin/env bash
set -e

# Chrome DevTools MCP is deliberately Mac-only: browser control is host-bound,
# so do not install it on a headless VPS (dev-mf). Attach mode drives the
# dedicated Chrome-Debug profile on this Mac; that browser is host-bound and
# must never be exposed through an Executor bridge or installed on dev-mf.
if [ "$(uname -s)" != "Darwin" ]; then
    echo "chrome-devtools MCP is Mac-only; skipping install on $(uname -s)."
    exit 0
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bash "$HERE/ensure-mcp.sh"

# Install the chrome-debug helper as a stable command on PATH. It launches the
# dedicated Chrome-Debug profile with --remote-debugging-port for attach mode.
HELPER="$HERE/chrome-debug.sh"
chmod 755 "$HELPER"
mkdir -p "$HOME/.local/bin"
LINK="$HOME/.local/bin/chrome-debug"
if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
    echo "install: $LINK exists and is not a symlink; leaving it untouched."
else
    ln -sfn "$HELPER" "$LINK"
    echo "install: chrome-debug helper linked at $LINK -> $HELPER"
fi
