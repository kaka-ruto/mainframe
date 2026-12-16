#!/usr/bin/env python3
"""Behavior tests for the real secrets-ops MCP server.

The server is spawned as a subprocess and spoken to over stdio JSON-RPC. Its
HTTP calls go to a local fake Infisical server, so no live writes or network
calls happen. All secret values used here are obvious fakes.

Run: python3 -m unittest discover -s mcp/servers/secrets-ops/tests -v
"""

import contextlib
import http.server
import json
import os
import select
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / "secrets_ops.py"
REPO_ALLOWLIST = HERE.parent / "allowlist.json"

FAKE_VALUES = {
    "client_id": "FAKE_VALUE_DO_NOT_USE_client_id",
    "client_secret": "FAKE_VALUE_DO_NOT_USE_client_secret",
    "VITE_SENTRY_DSN": "FAKE_VALUE_DO_NOT_USE_sentry_dsn",
}
WORKSPACES = [
    # The ops service targets the dedicated "ops" project, never agent-vault.
    {"id": "proj-ops", "slug": "ops", "name": "ops",
     "environments": [{"slug": "prod", "name": "Production", "id": "env-prod"}]},
    # Clearly named fixture used for "some other project" scenarios in tests.
    {"id": "proj-fixture-other", "slug": "fixture-other-project",
     "name": "Fixture other project",
     "environments": [{"slug": "prod", "name": "Production", "id": "env-prod"}]},
    {"id": "proj-website", "slug": "website", "name": "website",
     "environments": [{"slug": "prod", "name": "Production", "id": "env-prod"}]},
    {"id": "proj-kawibot", "slug": "kawibot", "name": "kawibot",
     "environments": [{"slug": "prod", "name": "Production", "id": "env-prod"}]},
]


class FakeInfisical(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    @property
    def state(self):
        return self.server.state

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        size = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(size) if size else b""
        return json.loads(raw) if raw else {}

    def _record(self, method, path, query, body):
        self.state["requests"].append({
            "method": method, "path": path, "query": query,
            "body": body, "auth": self.headers.get("Authorization"),
        })

    def _injected(self, path):
        status = self.state.get("fail_status")
        if status and path != "/api/v1/auth/universal-auth/login":
            self._send(status, {"message": "injected fake failure"})
            return True
        return False

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path, query = parsed.path, dict(urllib.parse.parse_qsl(parsed.query))
        body = self._body()
        self._record("POST", path, query, body)
        if self._injected(path):
            return
        if path == "/api/v1/auth/universal-auth/login":
            if body.get("clientId") == "WRONG_ID":
                self._send(401, {"message": "invalid credentials"})
            else:
                self._send(200, {"accessToken": "FAKE_TOKEN", "expiresIn": 3600})
            return
        routes = ("/api/v4/secrets/", "/api/v3/secrets/raw/")
        if any(path.startswith(r) for r in routes):
            if path.startswith("/api/v4") and self.state.get("v4_disabled"):
                self._send(404, {"message": "Route /api/v4/secrets not found"})
                return
            name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
            if name in self.state["secrets"]:
                self._send(409, {"message": "Secret already exists"})
            else:
                self.state["secrets"][name] = body.get("secretValue", "")
                self._send(200, {"secret": {"secretKey": name}})
            return
        self._send(404, {"message": "Route not found"})

    def do_PATCH(self):
        parsed = urllib.parse.urlparse(self.path)
        path, query = parsed.path, dict(urllib.parse.parse_qsl(parsed.query))
        body = self._body()
        self._record("PATCH", path, query, body)
        if self._injected(path):
            return
        routes = ("/api/v4/secrets/", "/api/v3/secrets/raw/")
        if any(path.startswith(r) for r in routes):
            if path.startswith("/api/v4") and self.state.get("v4_disabled"):
                self._send(404, {"message": "Route /api/v4/secrets not found"})
                return
            name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
            if name not in self.state["secrets"]:
                self._send(404, {"message": "Secret not found"})
            else:
                self.state["secrets"][name] = body.get("secretValue", "")
                self._send(200, {"secret": {"secretKey": name}})
            return
        self._send(404, {"message": "Route not found"})

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path, query = parsed.path, dict(urllib.parse.parse_qsl(parsed.query))
        self._record("GET", path, query, None)
        if self._injected(path):
            return
        if path == "/api/v1/workspace":
            self._send(200, {"workspaces": WORKSPACES})
            return
        if path in ("/api/v4/secrets", "/api/v3/secrets/raw"):
            if path.startswith("/api/v4") and self.state.get("v4_disabled"):
                self._send(404, {"message": "Route /api/v4/secrets not found"})
                return
            items = [
                {"secretKey": k, "secretValue": v}
                for k, v in sorted(self.state["secrets"].items())
            ]
            self._send(200, {"secrets": items})
            return
        self._send(404, {"message": "Route not found"})


@contextlib.contextmanager
def fake_infisical(initial=None):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeInfisical)
    server.state = {
        "secrets": dict(initial or {}),
        "requests": [],
        "fail_status": None,
        "v4_disabled": False,
    }
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class RunningServer:
    def __init__(self, port, audit_path, allowlist=None, writes=False, extra_env=None):
        env = os.environ.copy()
        env.update({
            "INFISICAL_HOST_URL": f"http://127.0.0.1:{port}",
            "INFISICAL_PROD_CLIENT_ID": "FAKE_READ_ID",
            "INFISICAL_PROD_CLIENT_SECRET": "FAKE_READ_SECRET",
            "INFISICAL_SECRETS_WRITER_CLIENT_ID": "FAKE_WRITE_ID",
            "INFISICAL_SECRETS_WRITER_CLIENT_SECRET": "FAKE_WRITE_SECRET",
            "SECRETS_OPS_ALLOWLIST": str(allowlist or REPO_ALLOWLIST),
            "SECRETS_OPS_AUDIT_LOG": str(audit_path),
            "SECRETS_OPS_ACTOR": "test-actor",
            "SECRETS_OPS_WRITES_ENABLED": "true" if writes else "false",
        })
        for key, value in (extra_env or {}).items():
            env[key] = value
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, text=True, bufsize=1,
        )
        self._id = 0

    def rpc(self, method, params=None, notify=False):
        self._id += 1
        msg = {"jsonrpc": "2.0", "method": method}
        if not notify:
            msg["id"] = self._id
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        ready, _, _ = select.select([self.proc.stdout], [], [], 15)
        if not ready:
            raise AssertionError("timed out waiting for secrets-ops response")
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("secrets-ops closed stdout: " + self.proc.stderr.read())
        return json.loads(line)

    def close(self):
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            with contextlib.suppress(Exception):
                stream.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=5)


def call_tool(server, name, args):
    resp = server.rpc("tools/call", {"name": name, "arguments": args})
    result = resp["result"]
    text = result["content"][0]["text"]
    return json.loads(text), result.get("isError", False)


def tool_names(server):
    resp = server.rpc("tools/list")
    return [t["name"] for t in resp["result"]["tools"]]


@contextlib.contextmanager
def running(port, audit, allowlist=None, writes=False, extra_env=None):
    srv = RunningServer(port, audit, allowlist, writes, extra_env)
    try:
        srv.rpc("initialize", {"protocolVersion": "2025-03-26"})
        srv.rpc("notifications/initialized", {}, notify=True)
        yield srv
    finally:
        srv.close()


class SecretsOpsTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)
        self.audit = self.root / "state" / "audit.jsonl"

    def tearDown(self):
        self.td.cleanup()

    def audit_entries(self):
        if not self.audit.exists():
            return []
        return [json.loads(line) for line in self.audit.read_text().splitlines() if line.strip()]


class ProfileTests(SecretsOpsTests):
    def test_read_profile_exposes_only_status(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                self.assertEqual(tool_names(srv), ["secrets_status"])

    def test_write_profile_exposes_writes_when_enabled(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                self.assertEqual(
                    set(tool_names(srv)),
                    {"secrets_status", "secrets_ensure", "secrets_rotate"},
                )

    def test_write_tools_hidden_and_unusable_when_disabled(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                out, is_err = call_tool(srv, "secrets_ensure", {
                    "service": "ops", "key": "client_id", "reason": "r", "trace_id": "t",
                    "value": "x",
                })
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "TOOL_NOT_AVAILABLE")


class AllowlistAndStatusTests(SecretsOpsTests):
    def test_real_allowlist_ops_targets_project_ops(self):
        services = json.loads(REPO_ALLOWLIST.read_text())["services"]
        self.assertEqual(
            services["ops"], {"project": "ops", "keys": ["client_id", "client_secret"]}
        )
        self.assertNotEqual(services["ops"]["project"], "agent-vault")

    def test_status_ops_resolves_project_ops_not_another_project(self):
        with fake_infisical({"client_id": FAKE_VALUES["client_id"]}) as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertFalse(is_err)
                self.assertEqual(out["project"], "ops")
                lists = [r for r in fake.state["requests"]
                         if r["method"] == "GET" and r["path"] == "/api/v4/secrets"]
                self.assertTrue(lists)
                self.assertEqual(lists[0]["query"]["projectId"], "proj-ops")
                self.assertFalse(any(
                    r.get("query", {}).get("projectId") in
                    ("proj-agent-vault", "proj-fixture-other")
                    for r in fake.state["requests"]
                ))

    def test_other_project_uses_named_fixture(self):
        allow = self.root / "fixture-allow.json"
        allow.write_text(json.dumps({"services": {
            "fixture-svc": {"project": "fixture-other-project", "keys": ["fixture_key"]},
        }}))
        with fake_infisical({"fixture_key": FAKE_VALUES["VITE_SENTRY_DSN"]}) as fake:
            with running(fake.server_address[1], self.audit, allowlist=allow) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "fixture-svc"})
                self.assertFalse(is_err)
                self.assertEqual(out["project"], "fixture-other-project")
                self.assertEqual(out["present"], ["fixture_key"])
                lists = [r for r in fake.state["requests"]
                         if r["method"] == "GET" and r["path"] == "/api/v4/secrets"]
                self.assertEqual(lists[0]["query"]["projectId"], "proj-fixture-other")

    def test_allowlist_denies_unknown_service(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "nope"})
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "SERVICE_NOT_ALLOWED")

    def test_allowlist_denies_unknown_key(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                out, is_err = call_tool(srv, "secrets_ensure", {
                    "service": "ops", "key": "EVIL_KEY", "reason": "r", "trace_id": "t",
                    "value": "x",
                })
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "KEY_NOT_ALLOWED")

    def test_status_returns_names_only_and_no_value_leaks(self):
        initial = {"client_id": FAKE_VALUES["client_id"]}
        with fake_infisical(initial) as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertFalse(is_err)
                self.assertEqual(out["present"], ["client_id"])
                self.assertEqual(out["missing"], ["client_secret"])
                self.assertEqual(out["counts"], {"allowed": 2, "present": 1, "missing": 1})
                blob = json.dumps(out) + self.audit.read_text()
                for value in FAKE_VALUES.values():
                    self.assertNotIn(value, blob)

    def test_status_wildcard_reports_discovered_names_only(self):
        initial = {"SOME_LIVE_KEY": FAKE_VALUES["client_id"]}
        with fake_infisical(initial) as fake:
            with running(fake.server_address[1], self.audit, writes=False) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "kawibot"})
                self.assertFalse(is_err)
                self.assertEqual(out["present"], ["SOME_LIVE_KEY"])
                self.assertEqual(out["missing"], [])
                self.assertNotIn(FAKE_VALUES["client_id"], json.dumps(out))

    def test_project_not_found_is_structured(self):
        allow = self.root / "allow.json"
        allow.write_text(json.dumps({"services": {
            "ghost": {"project": "does-not-exist", "keys": ["k"]},
        }}))
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, allowlist=allow) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ghost"})
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "PROJECT_NOT_FOUND")

    def test_upstream_failure_is_structured_and_leaks_nothing(self):
        with fake_infisical() as fake:
            fake.state["fail_status"] = 500
            with running(fake.server_address[1], self.audit) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "UPSTREAM_ERROR")
                self.assertEqual(out["error"]["status"], 500)
                self.assertNotIn("FAKE_TOKEN", json.dumps(out))

    def test_v3_fallback_works(self):
        with fake_infisical({"client_id": FAKE_VALUES["client_id"]}) as fake:
            fake.state["v4_disabled"] = True
            with running(fake.server_address[1], self.audit) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertFalse(is_err)
                self.assertEqual(out["present"], ["client_id"])
                self.assertTrue(any(r["path"].startswith("/api/v3/secrets/raw")
                                    for r in fake.state["requests"]))


class WriteTests(SecretsOpsTests):
    def base(self, **overrides):
        args = {"service": "ops", "key": "client_id", "reason": "incident-42",
                "trace_id": "trace-abc", "value": "NEW_FAKE_VALUE"}
        args.update(overrides)
        return args

    def test_ensure_requires_reason_and_trace_id(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                for missing in ("reason", "trace_id"):
                    args = self.base()
                    del args[missing]
                    out, is_err = call_tool(srv, "secrets_ensure", args)
                    self.assertTrue(is_err)
                    self.assertIn(missing.upper(), out["error"]["code"])

    def test_ensure_requires_a_value_or_generate(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                args = self.base()
                del args["value"]
                out, is_err = call_tool(srv, "secrets_ensure", args)
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "VALUE_REQUIRED")

    def test_ensure_creates_and_returns_metadata_only(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                out, is_err = call_tool(srv, "secrets_ensure", self.base())
                self.assertFalse(is_err)
                self.assertEqual(out["status"], "created")
                self.assertEqual(out["value_origin"], "supplied")
                self.assertNotIn("NEW_FAKE_VALUE", json.dumps(out))
                creates = [r for r in fake.state["requests"] if r["method"] == "POST"
                           and r["path"].endswith("/client_id")]
                self.assertEqual(len(creates), 1)
                self.assertEqual(creates[0]["body"]["secretValue"], "NEW_FAKE_VALUE")

    def test_ensure_conflicts_without_overwriting(self):
        with fake_infisical({"client_id": "ORIGINAL_FAKE"}) as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                out, is_err = call_tool(srv, "secrets_ensure", self.base())
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "ALREADY_EXISTS")
                self.assertEqual(fake.state["secrets"]["client_id"], "ORIGINAL_FAKE")
                self.assertFalse(any(r["method"] == "POST" and
                                     r["path"].endswith("/client_id")
                                     for r in fake.state["requests"]))

    def test_generate_is_random_sent_and_never_leaked(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                args = self.base()
                del args["value"]
                args["generate"] = True
                out, is_err = call_tool(srv, "secrets_ensure", args)
                self.assertFalse(is_err)
                self.assertEqual(out["value_origin"], "generated")
                creates = [r for r in fake.state["requests"] if r["method"] == "POST"
                           and r["path"].endswith("/client_id")]
                generated = creates[0]["body"]["secretValue"]
                self.assertTrue(len(generated) >= 32)
                blob = json.dumps(out) + self.audit.read_text()
                self.assertNotIn(generated, blob)
                # second generate differs (cryptographically random)
                args2 = dict(args, key="client_secret")
                call_tool(srv, "secrets_ensure", args2)
                creates2 = [r for r in fake.state["requests"] if r["method"] == "POST"
                            and r["path"].endswith("/client_secret")]
                self.assertNotEqual(generated, creates2[0]["body"]["secretValue"])

    def test_rotate_requires_confirm_and_existing_key(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                args = self.base()
                args.pop("confirm", None)
                out, is_err = call_tool(srv, "secrets_rotate", args)
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "CONFIRM_REQUIRED")
                out, is_err = call_tool(srv, "secrets_rotate", self.base(confirm="wrong"))
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "CONFIRM_REQUIRED")
                out, is_err = call_tool(srv, "secrets_rotate",
                                        self.base(confirm="rotate:client_id"))
                self.assertTrue(is_err)
                self.assertEqual(out["error"]["code"], "NOT_FOUND")

    def test_rotate_updates_and_never_leaks(self):
        with fake_infisical({"client_id": "OLD_FAKE"}) as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                out, is_err = call_tool(srv, "secrets_rotate",
                                        self.base(confirm="rotate:client_id",
                                                  value="ROTATED_FAKE"))
                self.assertFalse(is_err)
                self.assertEqual(out["status"], "updated")
                self.assertEqual(fake.state["secrets"]["client_id"], "ROTATED_FAKE")
                patches = [r for r in fake.state["requests"] if r["method"] == "PATCH"
                           and r["path"].endswith("/client_id")]
                self.assertEqual(len(patches), 1)
                self.assertEqual(patches[0]["body"]["secretValue"], "ROTATED_FAKE")
                blob = json.dumps(out) + self.audit.read_text()
                self.assertNotIn("ROTATED_FAKE", blob)
                self.assertNotIn("OLD_FAKE", blob)

    def test_audit_fields_and_mode(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit, writes=True) as srv:
                call_tool(srv, "secrets_status", {"service": "ops"})
                call_tool(srv, "secrets_ensure", self.base())
        entries = self.audit_entries()
        self.assertEqual(len(entries), 2)
        for e in entries:
            for field in ("timestamp", "action", "service", "environment", "path",
                          "key", "actor", "reason", "trace_id", "outcome"):
                self.assertIn(field, e)
            self.assertNotIn("value", e)
            self.assertNotIn("secretValue", e)
            self.assertNotIn("clientSecret", e)
            self.assertNotIn("accessToken", e)
        ensure = entries[-1]
        self.assertEqual(ensure["action"], "secrets_ensure")
        self.assertEqual(ensure["service"], "ops")
        self.assertEqual(ensure["environment"], "prod")
        self.assertEqual(ensure["path"], "/")
        self.assertEqual(ensure["key"], "client_id")
        self.assertEqual(ensure["actor"], "test-actor")
        self.assertEqual(ensure["reason"], "incident-42")
        self.assertEqual(ensure["trace_id"], "trace-abc")
        self.assertEqual(ensure["outcome"], "created")
        self.assertEqual(oct(self.audit.stat().st_mode & 0o777), "0o600")
        self.assertEqual(oct(self.audit.parent.stat().st_mode & 0o777), "0o700")

    def test_no_token_in_fake_auth_logging(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit) as srv:
                call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertTrue(any(r["auth"] == "Bearer FAKE_TOKEN"
                                    for r in fake.state["requests"]))
                # The fake server must receive the credential in the login body
                # (that is how Universal Auth works), but the MCP server's own
                # tool output and audit log must never carry it or the token.
                self.assertTrue(any(r["path"].endswith("/login") and
                                    r["body"].get("clientSecret") == "FAKE_READ_SECRET"
                                    for r in fake.state["requests"]))
                self.assertNotIn("FAKE_READ_SECRET", self.audit.read_text())
                self.assertNotIn("FAKE_TOKEN", self.audit.read_text())

    def test_tool_output_never_contains_login_secret(self):
        with fake_infisical() as fake:
            with running(fake.server_address[1], self.audit) as srv:
                out, is_err = call_tool(srv, "secrets_status", {"service": "ops"})
                self.assertFalse(is_err)
                self.assertNotIn("FAKE_READ_SECRET", json.dumps(out))
                self.assertNotIn("FAKE_TOKEN", json.dumps(out))


if __name__ == "__main__":
    unittest.main(verbosity=2)