#!/usr/bin/env bash
set -euo pipefail
# Dependency-free: python3 is already present on macOS and dev-mf. Symlink the
# executable into ~/.local/bin so sync-mcp can resolve an absolute command.
# __file__ is resolved through the symlink, so allowlist.json stays in the repo.
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/bin"
ln -sf "$HERE/secrets_ops.py" "$HOME/.local/bin/secrets-ops"
chmod +x "$HERE/secrets_ops.py"
command -v python3
"$HOME/.local/bin/secrets-ops" --help >/dev/null 2>&1 || true