# -*- coding: utf-8 -*-
"""Emit shell `start` calls from bridges.json, resolving {file:...}/{env:...} refs.
Generic: knows no app names, IDs, ports or paths. Only the config file does.
"""
import json, os, pathlib, shlex, sys

def resolve(value):
    if isinstance(value, str):
        if value.startswith("{file:") and value.endswith("}"):
            path = pathlib.Path(os.path.expanduser(value[6:-1]))
            if not path.exists():
                raise SystemExit(f"resolve: missing secret file {path}")
            return path.read_text().strip()
        if value.startswith("{env:") and value.endswith("}"):
            key = value[5:-1]
            if key not in os.environ:
                raise SystemExit(f"resolve: env {key} is not set")
            return os.environ[key]
        if value.startswith("~/"):
            return str(pathlib.Path(os.path.expanduser(value)))
    return value

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
print("GW=" + shlex.quote(cfg["gateway"]))
print("HOST=" + shlex.quote(cfg.get("host", "127.0.0.1")))
for bridge in cfg["bridges"]:
    args = [bridge["name"], str(bridge["port"]), resolve(bridge["command"])]
    for key, value in bridge.get("env", {}).items():
        args.append(f"{key}={resolve(value)}")
    print("start " + " ".join(shlex.quote(a) for a in args))