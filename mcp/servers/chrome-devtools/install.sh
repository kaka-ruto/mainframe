#!/usr/bin/env bash
set -e

# Chrome DevTools MCP is deliberately Mac-only: browser control is host-bound,
# so do not install it on a headless VPS (dev-mf). Managed mode launches its own
# Chrome; attach mode would expose logged-in tabs and is never used here.
if [ "$(uname -s)" != "Darwin" ]; then
    echo "chrome-devtools MCP is Mac-only; skipping install on $(uname -s)."
    exit 0
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bash "$HERE/ensure-mcp.sh"
