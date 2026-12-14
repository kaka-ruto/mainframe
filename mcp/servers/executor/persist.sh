#!/usr/bin/env bash
set -euo pipefail
# Install the declarative units that keep local Executor alive across reboots.
# Generic: commands/order come from services/*.yml, fleet scoping from fleet/*.yml,
# bridge definitions and {file:...} refs from bridges.json. No values here.
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"

cd "$REPO"
mf apply services

# On Linux, user units only start at boot when the user manager is lingering.
if command -v loginctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  loginctl enable-linger "$USER"
  echo "lingering enabled for $USER"
fi

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user status executor.service executor-bridges.service --no-pager || true
fi
