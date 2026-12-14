#!/usr/bin/env bash
set -euo pipefail
EXECUTOR_BIN="${EXECUTOR_BIN:-$(command -v executor || printf '%s/.local/bin/executor' "$HOME")}"
# Deploys the opt-in Argo CD Writer app from apps-writer.json using the
# all-tools-approval template. Kept separate from deploy-apps.sh so the
# un-gated generic template can never be used for the write profile.
HERE="$(cd "$(dirname "$0")" && pwd)"
OWNER="${EXECUTOR_OWNER:-local}"
CFG="${EXECUTOR_APPS_WRITER_FILE:-$HERE/apps-writer.json}"
TPL="${EXECUTOR_WRITER_TEMPLATE:-$HERE/index-writer.ts.tpl}"

framework=$("$EXECUTOR_BIN" call tools.executor.framework.release 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin)["execution"]["value"]["value"]["version"])')
existing=$("$EXECUTOR_BIN" call tools.executor.apps.list 2>/dev/null | python3 -c 'import sys,json; d=json.load(sys.stdin); print("\n".join(a["name"] for a in d["execution"]["value"]["value"]))')

python3 - "$CFG" "$TPL" "$framework" "$OWNER" "$existing" "$EXECUTOR_BIN" <<'PY'
import json, subprocess, sys
cfg, tpl, version, owner, existing, executor_bin = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], set(filter(None, sys.argv[5].splitlines())), sys.argv[6]
template = open(tpl, encoding="utf-8").read()
for app in json.load(open(cfg, encoding="utf-8"))["apps"]:
    name, url = app["name"], app["url"]
    if name in existing:
        print(f"ok      {name} (already installed)")
        continue
    index = template.replace("__ARGO_WRITER_URL__", json.dumps(url))
    pkg = json.dumps({"name": name.lower().replace(" ", "-"), "private": True, "type": "module", "dependencies": {"apps": version, "@modelcontextprotocol/sdk": "1.32.1"}})
    body = json.dumps({"body": {"owner": owner, "name": name, "files": [
        {"path": "index.ts", "content": index},
        {"path": "package.json", "content": pkg},
    ]}})
    result = subprocess.run([executor_bin, "call", "tools.executor.apps.deploy", "--input-file", "-"], input=body, text=True, capture_output=True)
    try:
        ok = json.loads(result.stdout)["execution"]["ok"]
    except Exception:
        ok = False
    print(f"deploy  {name}: {'ok' if ok else (result.stderr or result.stdout).strip()[:200]}")
PY