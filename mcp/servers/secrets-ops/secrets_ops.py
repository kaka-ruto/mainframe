#!/usr/bin/env python3
"""secrets-ops: dependency-free MCP server for allowlisted Infisical key ops.

Read-only by default. It exposes ``secrets_status`` which reports *key names*
(present / missing / allowed counts) for a service, and never returns, logs or
otherwise emits a secret value or an auth token.

An explicit opt-in write profile (SECRETS_OPS_WRITES_ENABLED=true) additionally
exposes ``secrets_ensure`` and ``secrets_rotate``. Both require a ``reason`` and
a ``trace_id``, refuse keys outside the allowlist, never overwrite an existing
key on ensure, require an explicit ``confirm`` on rotate, and return metadata
only. Every call is appended to an append-only JSONL audit log (mode 0600) that
never contains a value or a token.

Transport: newline-delimited JSON-RPC 2.0 over stdio. Only the Python standard
library is used (urllib for HTTP), so this runs unchanged on macOS and dev-mf.

Exact Infisical routes were verified against the installed @infisical/mcp source:
  POST /api/v1/auth/universal-auth/login   {clientId, clientSecret}
  GET  /api/v1/workspace                   -> {workspaces:[{id,slug,name,...}]}
  GET  /api/v4/secrets                     (list; fields via projectId)
  POST /api/v4/secrets/{name}              (create)
  PATCH /api/v4/secrets/{name}             (update)
with a fallback to the raw v3 routes (/api/v3/secrets/raw[/name], workspaceId)
for older self-hosted instances.

No credentials are taken from argv. Credentials are read from env values which
may be literal values or {file:/abs/path} references (OpenCode file refs).
"""

from __future__ import annotations

import getpass
import json
import os
import re
import secrets as pysecrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "secrets-ops"

MAX_RESPONSE_BYTES = 1_000_000
MAX_REQUEST_BYTES = 1_000_000
MAX_TEXT = 20_000
MAX_FIELD = 1_024
HTTP_TIMEOUT = 10

DEFAULT_HOST = "https://vault.anywaye.com"
FILE_REF = re.compile(r"^\{file:([^{}]+)\}$")


class OpsError(Exception):
    """A structured, caller-safe error (never carries secret material)."""

    def __init__(self, code, message, hint=None, status=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status = status

    def to_dict(self):
        out = {"code": self.code, "message": self.message}
        if self.hint:
            out["hint"] = self.hint
        if self.status is not None:
            out["status"] = self.status
        return out


# --------------------------------------------------------------------------- #
# Environment helpers
# --------------------------------------------------------------------------- #

def env_bool(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def read_ref(value):
    """Resolve an env value that may be a {file:/path} reference.

    OpenCode expands {file:...} for some fields but not all; accepting both a
    literal value and a reference makes the server correct either way. The
    resolved value is returned to the caller only in memory, never logged.
    """
    if not isinstance(value, str):
        return value
    match = FILE_REF.match(value.strip())
    if not match:
        return value
    path = Path(os.path.expanduser(match.group(1).strip()))
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise OpsError(
            "CREDENTIAL_FILE_UNREADABLE",
            "a referenced credential file could not be read",
            hint="check the file path and permissions (expected mode 0600)",
            status=getattr(exc, "errno", None),
        )


def first_env(*names):
    for name in names:
        value = os.environ.get(name)
        if value is not None and value != "":
            return value
    return None


def load_allowlist():
    path = os.environ.get("SECRETS_OPS_ALLOWLIST")
    if path:
        source = Path(os.path.expanduser(path))
    else:
        # Resolving symlinks keeps this correct when install.sh symlinks the
        # executable into ~/.local/bin: the allowlist stays beside the source.
        source = Path(__file__).resolve().parent / "allowlist.json"
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except OSError as exc:
        raise OpsError("ALLOWLIST_UNREADABLE", "allowlist config could not be read",
                       status=getattr(exc, "errno", None))
    except json.JSONDecodeError as exc:
        raise OpsError("ALLOWLIST_INVALID", "allowlist config is not valid JSON",
                       status=exc.lineno)
    services = data.get("services")
    if not isinstance(services, dict):
        raise OpsError("ALLOWLIST_INVALID", "allowlist must have a 'services' object")
    return services


def bounded_text(value, field):
    if not isinstance(value, str):
        raise OpsError("BAD_INPUT", f"{field} must be a string")
    value = value.strip()
    if not value:
        raise OpsError("BAD_INPUT", f"{field} must not be empty")
    if len(value) > MAX_FIELD:
        raise OpsError("BAD_INPUT", f"{field} is too long (max {MAX_FIELD} chars)")
    return value


# --------------------------------------------------------------------------- #
# Append-only audit log
# --------------------------------------------------------------------------- #

def audit(action, outcome, service=None, environment=None, path=None, key=None,
          reason=None, trace_id=None, detail=None):
    """Append one JSON object. Never accepts a value or token."""
    target = os.environ.get("SECRETS_OPS_AUDIT_LOG")
    if target:
        target = Path(os.path.expanduser(target))
    else:
        target = Path.home() / ".local" / "state" / "secrets-ops" / "audit.jsonl"
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "action": action,
        "service": service,
        "environment": environment,
        "path": path,
        "key": key,
        "actor": os.environ.get("SECRETS_OPS_ACTOR") or getpass.getuser(),
        "reason": (reason or "")[:MAX_FIELD],
        "trace_id": (trace_id or "")[:MAX_FIELD],
        "outcome": outcome,
        "server": SERVER_NAME,
    }
    if detail:
        entry["detail"] = str(detail)[:MAX_FIELD]
    line = json.dumps(entry, separators=(",", ":"), ensure_ascii=False) + "\n"
    try:
        parent = target.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(parent, 0o700)
        fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.chmod(target, 0o600)
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        # Auditing must never leak or crash the request path, but a failure is
        # visible on stderr so an operator can notice a broken audit trail.
        print("secrets-ops: warning: audit log write failed", file=sys.stderr)


# --------------------------------------------------------------------------- #
# Infisical HTTP client (stdlib only)
# --------------------------------------------------------------------------- #

class InfisicalClient:
    def __init__(self, host, read_creds, write_creds):
        self.host = host.rstrip("/")
        self.read_creds = read_creds
        self.write_creds = write_creds
        self._use_v4 = True  # first attempt v4, fall back to raw v3 on 404

    @staticmethod
    def _message_from(body):
        if isinstance(body, dict):
            msg = body.get("message")
            if isinstance(msg, str):
                return msg[:MAX_FIELD]
            if isinstance(msg, (dict, list)):
                return json.dumps(msg)[:MAX_FIELD]
        return ""

    def _request(self, method, path, token=None, body=None, params=None):
        url = self.host + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "User-Agent": f"{SERVER_NAME}/{VERSION}",
            "Accept": "application/json",
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise OpsError("RESPONSE_TOO_LARGE", "upstream response exceeded limit")
                if not raw:
                    return {}
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read(MAX_RESPONSE_BYTES).decode("utf-8"))
            except Exception:
                payload = {}
            err = OpsError(
                "UPSTREAM_ERROR",
                f"Infisical returned HTTP {exc.code}: {self._message_from(payload) or 'request failed'}",
                status=exc.code,
            )
            err._payload = payload
            raise err
        except urllib.error.URLError as exc:
            raise OpsError("HTTP_FAILURE", "could not reach Infisical (network or timeout)",
                           detail=str(exc.reason)[:MAX_FIELD])
        except (ValueError, UnicodeDecodeError):
            raise OpsError("BAD_UPSTREAM_RESPONSE", "Infisical returned a non-JSON response")

    def login(self, profile):
        creds = self.read_creds if profile == "read" else self.write_creds
        if not creds or not creds[0] or not creds[1]:
            raise OpsError(
                "MISSING_CREDENTIALS",
                f"no {profile} credentials are configured for this profile",
                hint="the relevant client id/secret file refs must be present in the MCP config",
            )
        body = {"clientId": creds[0], "clientSecret": creds[1]}
        result = self._request("POST", "/api/v1/auth/universal-auth/login", body=body)
        token = result.get("accessToken") if isinstance(result, dict) else None
        if not token:
            raise OpsError("LOGIN_FAILED", "Infisical login did not return an access token")
        return token

    def resolve_project(self, token, wanted):
        result = self._request("GET", "/api/v1/workspace", token=token)
        workspaces = result.get("workspaces") if isinstance(result, dict) else None
        if not isinstance(workspaces, list):
            raise OpsError("UPSTREAM_ERROR", "Infisical workspace response was malformed")
        project = next(
            (w for w in workspaces
             if isinstance(w, dict) and (w.get("slug") == wanted or w.get("id") == wanted)),
            None,
        )
        if project is None:
            raise OpsError(
                "PROJECT_NOT_FOUND",
                f"no accessible Infisical project matches slug '{wanted}'",
                hint="the allowlist project slug must exist and be visible to this identity",
            )
        project_id = project.get("id")
        if not project_id:
            raise OpsError("UPSTREAM_ERROR", "Infisical project had no id")
        return project_id

    def _secret_request(self, method, name, token, project_id, environment, path,
                        params=None, body=None):
        """Call the secrets API, preferring v4 and falling back to raw v3 on 404."""
        suffix = "/" + urllib.parse.quote(name, safe="") if name else ""
        if self._use_v4:
            fields = dict(params or {})
            payload = dict(body or {})
            fields["projectId"] = project_id
            payload["projectId"] = project_id
            fields["environment"] = environment
            payload["environment"] = environment
            fields["secretPath"] = path
            payload["secretPath"] = path
            try:
                return self._request(
                    method, "/api/v4/secrets" + suffix, token=token,
                    body=payload if method in ("POST", "PATCH", "PUT") else None,
                    params=fields if method == "GET" else None,
                )
            except OpsError as exc:
                if exc.status != 404:
                    raise
                self._use_v4 = False

        # raw v3 routes rename projectId -> workspaceId
        fields = dict(params or {})
        payload = dict(body or {})
        fields["workspaceId"] = project_id
        payload["workspaceId"] = project_id
        fields["environment"] = environment
        payload["environment"] = environment
        fields["secretPath"] = path
        payload["secretPath"] = path
        return self._request(
            method, "/api/v3/secrets/raw" + suffix, token=token,
            body=payload if method in ("POST", "PATCH", "PUT") else None,
            params=fields if method == "GET" else None,
        )

    def list_secret_keys(self, token, project_id, environment, path):
        """Return the set of key names in a folder. Values are never retained."""
        result = self._secret_request(
            "GET", None, token, project_id, environment, path,
            params={"includeImports": "false", "recursive": "false"},
        )
        secrets = result.get("secrets") if isinstance(result, dict) else None
        if not isinstance(secrets, list):
            raise OpsError("UPSTREAM_ERROR", "Infisical secrets response was malformed")
        names = set()
        for item in secrets:
            if isinstance(item, dict):
                name = item.get("secretKey") or item.get("secretName")
                if isinstance(name, str):
                    names.add(name)
        return names

    def create_secret(self, token, project_id, environment, path, key, value):
        return self._secret_request(
            "POST", key, token, project_id, environment, path,
            body={"secretName": key, "secretValue": value, "type": "shared"},
        )

    def update_secret(self, token, project_id, environment, path, key, value):
        return self._secret_request(
            "PATCH", key, token, project_id, environment, path,
            body={"secretName": key, "secretValue": value, "type": "shared"},
        )


def build_client():
    host = os.environ.get("INFISICAL_HOST_URL") or DEFAULT_HOST
    read_creds = (
        read_ref(first_env("INFISICAL_PROD_CLIENT_ID", "INFISICAL_CLIENT_ID",
                           "SECRETS_OPS_CLIENT_ID") or ""),
        read_ref(first_env("INFISICAL_PROD_CLIENT_SECRET", "INFISICAL_CLIENT_SECRET",
                           "SECRETS_OPS_CLIENT_SECRET") or ""),
    )
    write_creds = (
        read_ref(first_env("INFISICAL_SECRETS_WRITER_CLIENT_ID",
                           "SECRETS_OPS_WRITE_CLIENT_ID") or ""),
        read_ref(first_env("INFISICAL_SECRETS_WRITER_CLIENT_SECRET",
                           "SECRETS_OPS_WRITE_CLIENT_SECRET") or ""),
    )
    return InfisicalClient(host, read_creds, write_creds)


# --------------------------------------------------------------------------- #
# Tool handlers
# --------------------------------------------------------------------------- #

def common_args(args):
    service = bounded_text(args.get("service"), "service")
    environment = bounded_text(args.get("environment", "prod"), "environment")
    path = bounded_text(args.get("path", "/"), "path")
    return service, environment, path


def service_config(services, service, key=None):
    cfg = services.get(service)
    if not isinstance(cfg, dict):
        raise OpsError("SERVICE_NOT_ALLOWED",
                       f"service '{service}' is not in the allowlist",
                       hint="add the service to mcp/servers/secrets-ops/allowlist.json")
    project = cfg.get("project")
    keys = cfg.get("keys")
    if not isinstance(project, str) or not project or not isinstance(keys, list):
        raise OpsError("ALLOWLIST_INVALID", f"allowlist entry for '{service}' is malformed")
    if key is not None and "*" not in keys and key not in keys:
        raise OpsError("KEY_NOT_ALLOWED",
                       f"key '{key}' is not allowlisted for service '{service}'",
                       hint="add the key to the service's allowlist before provisioning it")
    return project, keys


def handle_status(args, ctx):
    service, environment, path = common_args(args)
    project_slug, keys = service_config(ctx["services"], service)
    client = ctx["client"]
    token = client.login("read")
    project_id = client.resolve_project(token, project_slug)
    found = client.list_secret_keys(token, project_id, environment, path)
    if "*" in keys:
        allowed = sorted(found)
        present = allowed
        missing = []
    else:
        allowed = list(keys)
        present = [k for k in allowed if k in found]
        missing = [k for k in allowed if k not in found]
    result = {
        "ok": True,
        "action": "secrets_status",
        "service": service,
        "project": project_slug,
        "environment": environment,
        "path": path,
        "allowed_keys": allowed,
        "present": present,
        "missing": missing,
        "counts": {"allowed": len(allowed), "present": len(present), "missing": len(missing)},
    }
    audit("secrets_status", "ok", service=service, environment=environment,
          path=path, key=None, reason=None, trace_id=None)
    return result


def require_write_context(args, ctx):
    if not ctx["writes_enabled"]:
        raise OpsError("WRITES_DISABLED",
                       "write tools are only available in the opt-in write profile",
                       hint="enable the secrets-ops-write MCP profile and set SECRETS_OPS_WRITES_ENABLED")
    service, environment, path = common_args(args)
    key = bounded_text(args.get("key"), "key")
    reason = args.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise OpsError("REASON_REQUIRED", "reason is required for an audited write")
    trace_id = args.get("trace_id")
    if not isinstance(trace_id, str) or not trace_id.strip():
        raise OpsError("TRACE_ID_REQUIRED", "trace_id is required for an audited write")
    reason = bounded_text(reason, "reason")
    trace_id = bounded_text(trace_id, "trace_id")
    project_slug, _keys = service_config(ctx["services"], service, key=key)
    return service, environment, path, key, reason, trace_id, project_slug


def resolve_write_value(args):
    value = args.get("value")
    if isinstance(value, str):
        if not value:
            raise OpsError("BAD_INPUT", "value must not be empty")
        return value, "supplied"
    if value is not None:
        raise OpsError("BAD_INPUT", "value must be a string")
    if args.get("generate") is True:
        return pysecrets.token_urlsafe(32), "generated"
    raise OpsError("VALUE_REQUIRED",
                   "provide a value, or set generate:true to create one server-side")


def handle_ensure(args, ctx):
    service, environment, path, key, reason, trace_id, project_slug = \
        require_write_context(args, ctx)
    value, origin = resolve_write_value(args)
    client = ctx["client"]
    token = client.login("write")
    project_id = client.resolve_project(token, project_slug)
    found = client.list_secret_keys(token, project_id, environment, path)
    if key in found:
        raise OpsError("ALREADY_EXISTS",
                       f"key '{key}' already exists; refusing to overwrite",
                       hint="use secrets_rotate with confirm to change an existing key")
    client.create_secret(token, project_id, environment, path, key, value)
    result = {
        "ok": True, "action": "secrets_ensure", "status": "created",
        "service": service, "project": project_slug, "environment": environment,
        "path": path, "key": key, "value_origin": origin,
        "reason": reason, "trace_id": trace_id,
    }
    audit("secrets_ensure", "created", service=service, environment=environment,
          path=path, key=key, reason=reason, trace_id=trace_id)
    return result


def handle_rotate(args, ctx):
    service, environment, path, key, reason, trace_id, project_slug = \
        require_write_context(args, ctx)
    confirm = args.get("confirm")
    if confirm not in (key, "rotate:" + key):
        raise OpsError("CONFIRM_REQUIRED",
                       "rotate requires confirm equal to the key name or 'rotate:<key>'",
                       hint=f"pass confirm='{key}' or confirm='rotate:{key}'")
    value, origin = resolve_write_value(args)
    client = ctx["client"]
    token = client.login("write")
    project_id = client.resolve_project(token, project_slug)
    found = client.list_secret_keys(token, project_id, environment, path)
    if key not in found:
        raise OpsError("NOT_FOUND",
                       f"key '{key}' does not exist; refusing to create it via rotate",
                       hint="use secrets_ensure to create a new key")
    client.update_secret(token, project_id, environment, path, key, value)
    result = {
        "ok": True, "action": "secrets_rotate", "status": "updated",
        "service": service, "project": project_slug, "environment": environment,
        "path": path, "key": key, "value_origin": origin,
        "reason": reason, "trace_id": trace_id,
    }
    audit("secrets_rotate", "updated", service=service, environment=environment,
          path=path, key=key, reason=reason, trace_id=trace_id)
    return result


# --------------------------------------------------------------------------- #
# MCP tool definitions and dispatch
# --------------------------------------------------------------------------- #

STATUS_TOOL = {
    "name": "secrets_status",
    "description": ("Report allowlisted key names for a service and which are present "
                    "or missing. Returns names and counts only - never values."),
    "inputSchema": {
        "type": "object",
        "properties": {
            "service": {"type": "string", "description": "Allowlisted service slug (e.g. ops, website)"},
            "environment": {"type": "string", "description": "Infisical environment slug", "default": "prod"},
            "path": {"type": "string", "description": "Secret folder path", "default": "/"},
        },
        "required": ["service"],
    },
    "annotations": {"readOnlyHint": True, "destructiveHint": False},
}

ENSURE_TOOL = {
    "name": "secrets_ensure",
    "description": ("Write profile only. Create an allowlisted key that does not exist yet. "
                    "Requires reason and trace_id; never overwrites; returns metadata only."),
    "inputSchema": {
        "type": "object",
        "properties": {
            "service": {"type": "string"},
            "environment": {"type": "string", "default": "prod"},
            "path": {"type": "string", "default": "/"},
            "key": {"type": "string", "description": "Must be in the service allowlist"},
            "value": {"type": "string", "description": "Value to store. Omit with generate:true to generate server-side."},
            "generate": {"type": "boolean", "description": "Generate a strong random value when value is omitted"},
            "reason": {"type": "string", "description": "Why this write is happening (audited)"},
            "trace_id": {"type": "string", "description": "Canonical correlation id (audited)"},
        },
        "required": ["service", "key", "reason", "trace_id"],
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": False},
}

ROTATE_TOOL = {
    "name": "secrets_rotate",
    "description": ("Write profile only. Update an existing allowlisted key. Requires reason, "
                    "trace_id and confirm equal to the key or 'rotate:<key>'; returns metadata only."),
    "inputSchema": {
        "type": "object",
        "properties": {
            "service": {"type": "string"},
            "environment": {"type": "string", "default": "prod"},
            "path": {"type": "string", "default": "/"},
            "key": {"type": "string"},
            "value": {"type": "string"},
            "generate": {"type": "boolean"},
            "reason": {"type": "string"},
            "trace_id": {"type": "string"},
            "confirm": {"type": "string", "description": "Must equal key or 'rotate:<key>'"},
        },
        "required": ["service", "key", "reason", "trace_id", "confirm"],
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": True},
}

HANDLERS = {
    "secrets_status": handle_status,
    "secrets_ensure": handle_ensure,
    "secrets_rotate": handle_rotate,
}

INSTRUCTIONS = (
    "secrets-ops exposes allowlisted Infisical key metadata. secrets_status returns key "
    "names and counts only; it never returns secret values. Write tools (secrets_ensure, "
    "secrets_rotate) exist only in the opt-in write profile, require reason and trace_id, "
    "and return metadata only. Use the canonical trace_id / X-Trace-Id correlation key."
)


def tool_defs(writes_enabled):
    tools = [STATUS_TOOL]
    if writes_enabled:
        tools.extend([ENSURE_TOOL, ROTATE_TOOL])
    return tools


def tool_result(obj, is_error=False):
    text = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT]
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def handle_request(req, ctx):
    if not isinstance(req, dict):
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    if method == "initialize":
        requested = params.get("protocolVersion") or PROTOCOL_VERSION
        result = {
            "protocolVersion": requested,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": VERSION},
            "instructions": INSTRUCTIONS,
        }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None  # notification, no reply

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id,
                "result": {"tools": tool_defs(ctx["writes_enabled"])}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        available = {t["name"] for t in tool_defs(ctx["writes_enabled"])}
        if name not in available or name not in HANDLERS:
            err = OpsError("TOOL_NOT_AVAILABLE", f"tool '{name}' is not available on this profile")
            audit(str(name or "unknown"), "denied", detail=err.code)
            return {"jsonrpc": "2.0", "id": req_id, "result": tool_result(
                {"ok": False, "error": err.to_dict()}, is_error=True)}
        try:
            result = HANDLERS[name](args, ctx)
            return {"jsonrpc": "2.0", "id": req_id, "result": tool_result(result)}
        except OpsError as exc:
            audit(str(name), "error",
                  service=args.get("service"), environment=args.get("environment"),
                  path=args.get("path"), key=args.get("key"),
                  reason=args.get("reason"), trace_id=args.get("trace_id"),
                  detail=exc.code)
            return {"jsonrpc": "2.0", "id": req_id, "result": tool_result(
                {"ok": False, "error": exc.to_dict()}, is_error=True)}
        except Exception:
            # Never echo an exception string: it may contain upstream details.
            audit(str(name), "error", detail="internal_error")
            err = OpsError("INTERNAL_ERROR", "internal error while handling tool call")
            return {"jsonrpc": "2.0", "id": req_id, "result": tool_result(
                {"ok": False, "error": err.to_dict()}, is_error=True)}

    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": -32601, "message": "Method not found"}}


def emit(message):
    sys.stdout.write(json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    ctx = {
        "writes_enabled": env_bool("SECRETS_OPS_WRITES_ENABLED", False),
        "services": None,
        "client": None,
    }
    try:
        ctx["services"] = load_allowlist()
        ctx["client"] = build_client()
    except OpsError as exc:
        # Startup failures are reported on stderr and as a structured error
        # rather than crashing silent. Tools still answer so clients handshake.
        print(f"secrets-ops: startup error: {exc.code}", file=sys.stderr)
        ctx["startup_error"] = exc.to_dict()

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        if len(line) > MAX_REQUEST_BYTES:
            emit({"jsonrpc": "2.0", "id": None,
                  "error": {"code": -32600, "message": "Request too large"}})
            continue
        try:
            req = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            emit({"jsonrpc": "2.0", "id": None,
                  "error": {"code": -32700, "message": "Parse error"}})
            continue
        response = handle_request(req, ctx)
        if response is not None:
            emit(response)
    return 0


if __name__ == "__main__":
    sys.exit(main())