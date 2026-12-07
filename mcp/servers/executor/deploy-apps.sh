#!/usr/bin/env bash
set -euo pipefail
# Generic: app names/URLs come from apps.json; owner defaults to local Executor.
HERE="$(cd "$(dirname "$0")" && pwd)"
OWNER="${EXECUTOR_OWNER:-local}"
CFG="${EXECUTOR_APPS_FILE:-$HERE/apps.json}"

framework=$(executor call tools.executor.framework.release 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin)["execution"]["value"]["value"]["version"])')
existing=$(executor call tools.executor.apps.list 2>/dev/null | python3 -c 'import sys,json; d=json.load(sys.stdin); print("\n".join(a["name"] for a in d["execution"]["value"]["value"]))')

python3 - "$CFG" "$framework" "$OWNER" "$existing" <<'PY'
import json, subprocess, sys
cfg, version, owner, existing = sys.argv[1], sys.argv[2], sys.argv[3], set(filter(None, sys.argv[4].splitlines()))
for app in json.load(open(cfg))["apps"]:
    name, url = app["name"], app["url"]
    if name in existing:
        print(f"ok      {name} (already installed)")
        continue
    index = f'''import {{ defineApp, toolAnnotations, withApprovals }} from "apps";
import {{ mcpRouter }} from "apps/mcp";
import {{ always }} from "apps/operations/approval";

export default defineApp({{}}, async ({{ signal, cache }}) => ({{
  tools: withApprovals(await mcpRouter({{ url: {json.dumps(url)}, cache, signal }}),
    (tool) => (toolAnnotations(tool)?.destructiveHint === true ? always() : undefined),
  ),
}}));
'''
    pkg = json.dumps({"name": name.lower().replace(" ", "-"), "private": True, "type": "module", "dependencies": {"apps": version, "@modelcontextprotocol/sdk": "1.32.1"}})
    body = json.dumps({"body": {"owner": owner, "name": name, "files": [
        {"path": "index.ts", "content": index},
        {"path": "package.json", "content": pkg},
    ]}})
    result = subprocess.run(["executor", "call", "tools.executor.apps.deploy", "--input-file", "-"], input=body, text=True, capture_output=True)
    try:
        ok = json.loads(result.stdout)["execution"]["ok"]
    except Exception:
        ok = False
    print(f"deploy  {name}: {'ok' if ok else (result.stderr or result.stdout).strip()[:200]}")
PY