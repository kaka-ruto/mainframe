#!/usr/bin/env bash
set -euo pipefail
# Generic: renders the template with identifiers from verify.json and its env refs.
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="${TMPDIR:-/tmp}/executor-verify-apps.js"
ENVFILE="$(python3 -c 'import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1])).get("envFile", "")))' "$HERE/verify.json")"
if [ -n "$ENVFILE" ] && [ -f "$ENVFILE" ]; then set -a; . "$ENVFILE"; set +a; fi
python3 - "$HERE/verify.json" "$HERE/verify-apps.js.tpl" "$TMP" <<'PY'
import json, os, pathlib, sys
cfg = json.load(open(sys.argv[1]))
tpl = pathlib.Path(sys.argv[2]).read_text()
ref = cfg["infisical"]["projectIdRef"]
project = os.environ.get(ref[5:-1], "") if ref.startswith("{env:") and ref.endswith("}") else ""
rendered = (tpl
    .replace("__CF_ACCOUNT_ID__", cfg["cloudflare"]["accountId"])
    .replace("__INFISICAL_PROJECT_ID__", project)
    .replace("__INFISICAL_ENV__", cfg["infisical"]["environment"])
    .replace("__INFISICAL_PATH__", cfg["infisical"]["path"]))
pathlib.Path(sys.argv[3]).write_text(rendered)
PY
executor execute --file "$TMP"