#!/usr/bin/env bash
set -euo pipefail
# Idempotent LOCAL (no cloud) Executor setup. All personal values live in JSON data files.
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"

if ! command -v executor >/dev/null 2>&1; then "$HERE/install.sh"; fi
"$HERE/ensure-path.sh"
if ! curl -fsS http://127.0.0.1:4312/ >/dev/null 2>&1; then
  echo "Starting local Executor service..."
  executor serve >/dev/null 2>&1 &
  for i in 1 2 3 4 5; do curl -fsS http://127.0.0.1:4312/ >/dev/null 2>&1 && break; sleep 1; done
fi
curl -fsS http://127.0.0.1:4312/ >/dev/null 2>&1 || { echo "Executor local not reachable at :4312" >&2; exit 1; }

"$HERE/bridges.sh"
"$HERE/deploy-apps.sh"
(cd "$REPO" && agents/opencode/bin/sync-mcp) || true
(cd "$REPO" && mf mcp apply) || true
echo "Executor local setup complete."
echo "Cloudflare still needs an OAuth account connection in the dashboard."