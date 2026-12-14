#!/usr/bin/env bash
set -euo pipefail
# Generic: all names, ports, commands and credentials come from bridges.json.
HERE="$(cd "$(dirname "$0")" && pwd)"
LOGDIR="${TMPDIR:-/tmp}/executor-local-mcp"
mkdir -p "$LOGDIR"

start() {
  local name="$1" port="$2" cmd="$3"; shift 3
  if curl -fsS "http://${HOST}:${port}/healthz" >/dev/null 2>&1; then
    echo "ok      ${name} bridge :${port}"
    return
  fi
  echo "start   ${name} bridge :${port}"
  nohup env "$@" $GW --stdio "$cmd" --outputTransport streamableHttp \
    --port "$port" --host "$HOST" --healthEndpoint /healthz \
    > "$LOGDIR/${name}.log" 2>&1 &
}

ENVFILE="$(python3 -c 'import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1])).get("envFile", "")))' "$HERE/bridges.json")"
if [ -n "$ENVFILE" ] && [ -f "$ENVFILE" ]; then
  set -a; . "$ENVFILE"; set +a
fi

eval "$(python3 "$HERE/lib/resolve.py" "$HERE/bridges.json")"
sleep 3
python3 - "$HERE/bridges.json" "$HOST" <<'PY'
import json, sys, urllib.request
cfg = json.load(open(sys.argv[1]))
host = sys.argv[2]
for bridge in cfg["bridges"]:
    port = bridge["port"]
    try:
        urllib.request.urlopen(f"http://{host}:{port}/healthz", timeout=2)
        print(f"ready   :{port}")
    except Exception:
        print(f"FAILED  :{port} (see $TMPDIR/executor-local-mcp/{bridge['name']}.log)")
PY

# HTTP bridges already speak streamable HTTP; no stdio gateway is needed.
python3 - "$HERE/bridges.json" "$HOST" <<'PYOP'
import json, os, shlex, subprocess, sys, urllib.request
cfg = json.load(open(sys.argv[1]))
host = sys.argv[2]
logdir = os.path.join(os.environ.get("TMPDIR", "/tmp"), "executor-local-mcp")
os.makedirs(logdir, exist_ok=True)
for bridge in cfg.get("httpBridges", []):
    name, port, command = bridge["name"], bridge["port"], bridge["command"]
    try:
        urllib.request.urlopen(f"http://{host}:{port}/healthz", timeout=2)
        print(f"ok      {name} proxy :{port}")
        continue
    except Exception:
        pass
    print(f"start   {name} proxy :{port}")
    with open(os.path.join(logdir, name + ".log"), "ab") as out:
        tokens = [os.path.expanduser(t) for t in shlex.split(command)]
        subprocess.Popen(tokens, stdout=out, stderr=out, start_new_session=True)
PYOP
sleep 2
