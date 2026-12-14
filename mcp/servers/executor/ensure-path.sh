#!/usr/bin/env bash
set -euo pipefail
# Ensure a bare executor works in a minimal environment (desktop app, cron,
# SSH without profile, deploy scripts). npm/mise install the CLI under a prefix
# that is only on an interactive shell PATH, so install a /usr/local/bin
# wrapper. Re-run after upgrading the CLI.
HERE="$(cd "$(dirname "$0")" && pwd)"

clean_ok() {
  env -i HOME="$HOME" PATH=/usr/local/bin:/usr/bin:/bin executor --version >/dev/null 2>&1
}

if clean_ok; then
  echo "ok      executor resolves in a clean environment"
  exit 0
fi

src=""
for candidate in "$(command -v executor 2>/dev/null || true)" \
  "$HOME/.local/bin/executor" \
  "$HOME/.local/share/mise/installs/node/22/bin/executor"; do
  if [ -n "$candidate" ] && [ -e "$candidate" ]; then src="$candidate"; break; fi
done
[ -n "$src" ] || { echo "ensure-executor-path: no executor install found" >&2; exit 1; }

real="$(python3 - "$src" <<'PY'
import os, sys
print(os.path.realpath(os.path.expanduser(sys.argv[1])))
PY
)"
node=""
case "$real" in
  *.mjs|*.js)
    for candidate in "$(command -v node 2>/dev/null || true)" \
      "$HOME/.local/share/mise/installs/node/22/bin/node" /usr/bin/node; do
      if [ -n "$candidate" ] && [ -x "$candidate" ]; then node="$candidate"; break; fi
    done
    [ -n "$node" ] || { echo "ensure-executor-path: node not found for $real" >&2; exit 1; }
    ;;
esac

tmp="$(mktemp)"
python3 - "$node" "$real" "$tmp" <<'PY'
import os, sys
node, real, tmp = sys.argv[1:4]
with open(tmp, "w", encoding="utf-8") as f:
    f.write("#!/bin/sh\n")
    f.write(('exec "' + node + '" "' + real + '" "$@"\n') if node else ('exec "' + real + '" "$@"\n'))
os.chmod(tmp, 0o755)
PY
if [ -w /usr/local/bin ]; then
  mv -f "$tmp" /usr/local/bin/executor
else
  sudo install -m 755 "$tmp" /usr/local/bin/executor
  rm -f "$tmp"
fi
echo "installed /usr/local/bin/executor wrapper -> $real"
clean_ok || { echo "ensure-executor-path: clean-env verification failed" >&2; exit 1; }
echo "ok      executor resolves in a clean environment"