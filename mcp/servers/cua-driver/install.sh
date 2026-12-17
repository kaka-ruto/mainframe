#!/usr/bin/env bash
set -e

# Ensure ~/.local/bin is on PATH
export PATH="$HOME/.local/bin:$PATH"

if [ "$(uname -s)" != "Darwin" ]; then
    echo "Cua Driver desktop control is disabled on non-Mac fleet machines (dev-mf is headless)."
    exit 0
fi

need_install=0
if ! command -v cua-driver >/dev/null 2>&1; then
    need_install=1
elif ! cua-driver --version 2>/dev/null | grep -qE "^[0-9]+\."; then
    need_install=1
fi

if [ "$need_install" = "1" ]; then
    echo "Installing Cua Driver (native desktop computer use)..."
    /bin/bash -c "$(curl -fsSL https://cua.ai/driver/install.sh)"
fi

echo "cua-driver MCP available at $(command -v cua-driver) ($(cua-driver --version 2>/dev/null))"

# Keep this fleet local-only: telemetry is opt-out and persists in ~/.cua-driver.
cua-driver telemetry disable 2>/dev/null || true

echo ""
echo "macOS TCC grants attach to CuaDriver.app, not to a raw binary path."
echo "  Grant Accessibility + Screen Recording to CuaDriver.app in System Settings,"
echo "  or run: cua-driver permissions grant"
echo "  Check health with: cua-driver status && cua-driver list-tools"
echo "  Pair the signed-in browser explicitly with: cua-driver mcp --grant existing-profile"
