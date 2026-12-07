#!/usr/bin/env bash
set -e
export PATH="$HOME/.local/bin:$PATH"

if ! command -v executor >/dev/null 2>&1; then
  echo "Installing Executor CLI..."
  npm i -g executor@beta
fi

echo "executor available at $(command -v executor) ($(executor --version 2>/dev/null | head -1))"
echo ""
echo "Local mode (no cloud): start the desktop app, or run 'executor serve' / 'executor' once."
echo "Then run: mcp/servers/executor/bootstrap.sh"
