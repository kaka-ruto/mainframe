#!/usr/bin/env python3
"""Regression tests for agents/opencode/bin/sync-mcp validation.

Run: python3 agents/opencode/bin/test_sync_mcp.py -v
"""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("sync-mcp")
_spec = importlib.util.spec_from_loader(
    "sync_mcp", SourceFileLoader("sync_mcp", str(SCRIPT))
)
sync_mcp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync_mcp)

HOME = os.path.expanduser("~")


class ValidationTests(unittest.TestCase):
    """Unit tests for validate_servers and expand_refs."""

    # Bug 1: an MCP version string in a remote server's protocol made OpenCode
    # silently skip the server (ops had "2025-03-26").
    def test_remote_version_protocol_is_rejected(self):
        errors = sync_mcp.validate_servers(
            {
                "ops": {
                    "type": "remote",
                    "url": "https://ops.anywaye.com/mcp",
                    "protocol": "2025-03-26",
                }
            }
        )
        self.assertTrue(errors)
        self.assertTrue(any("ops" in e and "protocol" in e for e in errors), errors)

    def test_remote_protocol_auto_and_legacy_accepted(self):
        for protocol in ("auto", "legacy"):
            with self.subTest(protocol=protocol):
                errors = sync_mcp.validate_servers(
                    {
                        "ops": {
                            "type": "remote",
                            "url": "https://ops.anywaye.com/mcp",
                            "protocol": protocol,
                        }
                    }
                )
                self.assertEqual(errors, [])

    def test_local_version_protocol_allowed(self):
        # web-fetch/web-search carry a version-style protocol and work fine;
        # the rule must be scoped to remote servers only.
        errors = sync_mcp.validate_servers(
            {
                "web-fetch": {
                    "type": "local",
                    "command": ["/usr/local/bin/web-fetch", "mcp"],
                    "protocol": "2026-07-28",
                }
            }
        )
        self.assertEqual(errors, [])

    # Bug 2: OpenCode does not expand {file:~/...} in remote headers, so the
    # path must be absolute by the time the config is written.
    def test_unexpanded_tilde_file_ref_in_header_rejected(self):
        errors = sync_mcp.validate_servers(
            {
                "ops": {
                    "type": "remote",
                    "url": "https://ops.anywaye.com/mcp",
                    "headers": {
                        "Authorization": "Bearer {file:~/.config/secrets/OPS_AGENT_TOKEN}"
                    },
                }
            }
        )
        self.assertTrue(any("ops" in e and "absolute" in e for e in errors), errors)

    def test_expanded_file_ref_in_header_accepted(self):
        spec = {
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "headers": {
                    "Authorization": "Bearer {file:~/.config/secrets/OPS_AGENT_TOKEN}"
                },
            }
        }
        expanded = sync_mcp.expand_refs(spec)
        self.assertEqual(sync_mcp.validate_servers(expanded), [])
        header = expanded["ops"]["headers"]["Authorization"]
        self.assertNotIn("~/", header)
        self.assertIn("{file:" + HOME + "/", header)

    def test_embedded_file_refs_expanded_and_validated(self):
        # HEAD fixed expand_refs to handle refs embedded mid-string.
        spec = {
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "headers": {"X-Multi": "a {file:~/one} b {file:~/two} c"},
            }
        }
        expanded = sync_mcp.expand_refs(spec)
        self.assertEqual(sync_mcp.validate_servers(expanded), [])
        self.assertEqual(
            expanded["ops"]["headers"]["X-Multi"],
            "a {file:" + HOME + "/one} b {file:" + HOME + "/two} c",
        )

    def test_relative_file_ref_in_header_rejected(self):
        errors = sync_mcp.validate_servers(
            {
                "ops": {
                    "type": "remote",
                    "url": "https://ops.anywaye.com/mcp",
                    "headers": {"X-Token": "Bearer {file:./secrets/token}"},
                }
            }
        )
        self.assertTrue(any("ops" in e and "absolute" in e for e in errors), errors)

    def test_malformed_entries_rejected(self):
        cases = {
            "not-an-object": "oops",
            "missing-url": {"type": "remote"},
            "blank-url": {"type": "remote", "url": "   "},
            "bad-type": {"type": "websocket", "url": "https://x"},
            "missing-command": {"type": "local"},
            "empty-command": {"type": "local", "command": []},
            "headers-not-object": {
                "type": "remote",
                "url": "https://x",
                "headers": [],
            },
            "header-not-string": {
                "type": "remote",
                "url": "https://x",
                "headers": {"X": 42},
            },
        }
        for name, entry in cases.items():
            with self.subTest(name=name):
                errors = sync_mcp.validate_servers({name: entry})
                self.assertTrue(errors, f"{name} should be rejected")
                self.assertTrue(any(name in e for e in errors), errors)

    def test_known_good_config_passes(self):
        # Mirrors the shape currently written to ~/.config/opencode/opencode.json:
        # file refs are absolute and remote ops has no protocol.
        servers = {
            "web-fetch": {
                "type": "local",
                "command": ["/usr/local/bin/web-fetch", "mcp"],
                "protocol": "2026-07-28",
            },
            "cve-now": {"type": "remote", "url": "https://mcp.cve.now/mcp"},
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "headers": {
                    "Authorization": "Bearer {file:" + HOME + "/.config/secrets/OPS_AGENT_TOKEN}"
                },
            },
        }
        self.assertEqual(sync_mcp.validate_servers(servers), [])

    def test_resolve_extra_command_localizes_remaining_tokens(self):
        with mock.patch.object(
            sync_mcp, "resolve_command", return_value="/opt/bin/infisical-mcp"
        ):
            spec = sync_mcp.resolve_extra_command(
                {"type": "local", "command": ["infisical-mcp", "~/config.json"]}
            )
        self.assertEqual(
            spec["command"], ["/opt/bin/infisical-mcp", HOME + "/config.json"]
        )


class CheckModeTests(unittest.TestCase):
    """Wire-up tests: main() must validate in --check before writing."""

    def run_sync(self, source_servers, extra_servers=None, sync_first=False, expand=None, resolve=None, capture=None):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "mcp" / "config.json"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({"mcp": {"servers": source_servers}}))

            extras = []
            if extra_servers is not None:
                extra = root / "agents" / "opencode" / "mcp-ops.json"
                extra.parent.mkdir(parents=True)
                extra.write_text(json.dumps({"mcp": {"servers": extra_servers}}))
                extras = [extra]

            target = root / "opencode.json"
            target.write_text(json.dumps({"mcp": {"servers": {}}}))
            targets = [target, target.with_suffix(".jsonc")]

            enabled = set(source_servers) | set(extra_servers or {})
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(sync_mcp, "SOURCE", source), mock.patch.object(
                sync_mcp, "EXTRAS", extras
            ), mock.patch.object(sync_mcp, "TARGET", target), mock.patch.object(
                sync_mcp, "TARGETS", targets
            ), mock.patch.object(
                sync_mcp, "enabled_servers", return_value=enabled
            ), contextlib.redirect_stdout(
                stdout
            ), contextlib.redirect_stderr(stderr):
                if expand is None:
                    expand_ctx = contextlib.nullcontext()
                else:
                    expand_ctx = mock.patch.object(
                        sync_mcp, "expand_refs", side_effect=expand
                    )
                if resolve is None:
                    resolve_ctx = contextlib.nullcontext()
                else:
                    resolve_ctx = mock.patch.object(
                        sync_mcp, "resolve_command", side_effect=resolve
                    )
                with expand_ctx, resolve_ctx:
                    if sync_first:
                        with mock.patch("sys.argv", ["sync-mcp"]):
                            sync_mcp.main()
                    with mock.patch("sys.argv", ["sync-mcp", "--check"]):
                        rc = sync_mcp.main()
            if capture is not None:
                capture.append(json.loads(target.read_text()))
            return rc, stdout.getvalue(), stderr.getvalue(), targets

    def test_check_rejects_bad_protocol_before_writing(self):
        extra = {
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "protocol": "2025-03-26",
            }
        }
        rc, _out, err, targets = self.run_sync({}, extra)
        self.assertEqual(rc, 1, err)
        self.assertIn("ops", err)
        self.assertIn("protocol", err)
        self.assertIn("refusing to write", err)
        for target in targets:
            self.assertFalse(target.exists(), "invalid config must not be written")

    def test_check_rejects_unexpanded_header_when_expansion_regresses(self):
        extra = {
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "headers": {
                    "Authorization": "Bearer {file:~/.config/secrets/OPS_AGENT_TOKEN}"
                },
            }
        }
        rc, _out, err, targets = self.run_sync({}, extra, expand=lambda v: v)
        self.assertEqual(rc, 1, err)
        self.assertIn("ops", err)
        self.assertIn("absolute", err)
        for target in targets:
            self.assertFalse(target.exists(), "invalid config must not be written")

    def test_check_passes_valid_config(self):
        source = {"cve-now": {"type": "http", "url": "https://mcp.cve.now/mcp"}}
        extra = {
            "ops": {
                "type": "remote",
                "url": "https://ops.anywaye.com/mcp",
                "headers": {
                    "Authorization": "Bearer {file:~/.config/secrets/OPS_AGENT_TOKEN}"
                },
            }
        }
        rc, out, err, _targets = self.run_sync(source, extra, sync_first=True)
        self.assertEqual(rc, 0, err)
        self.assertIn("in sync", out)
        self.assertNotIn("refusing to write", err)

    def test_extras_bare_command_resolved(self):
        extra = {
            "infisical": {
                "type": "local",
                "command": ["infisical-mcp"],
                "environment": {"INFISICAL_HOST_URL": "http://localhost:8090"},
            }
        }
        captured = []
        rc, _out, err, _targets = self.run_sync(
            {}, extra, sync_first=True, resolve=lambda name: "/opt/bin/" + name,
            capture=captured,
        )
        self.assertEqual(rc, 0, err)
        written = captured[0]
        self.assertEqual(
            written["mcp"]["servers"]["infisical"]["command"],
            ["/opt/bin/infisical-mcp"],
        )

    def test_extras_npx_command_first_token_resolved(self):
        extra = {
            "npx-extra": {
                "type": "local",
                "command": ["npx", "-y", "@infisical/mcp@0.1.0"],
            }
        }
        calls = []

        def resolve(name):
            calls.append(name)
            return "/opt/bin/" + name

        captured = []
        rc, _out, err, _targets = self.run_sync(
            {}, extra, sync_first=True, resolve=resolve, capture=captured
        )
        self.assertEqual(rc, 0, err)
        written = captured[0]
        self.assertEqual(
            written["mcp"]["servers"]["npx-extra"]["command"],
            ["/opt/bin/npx", "-y", "@infisical/mcp@0.1.0"],
        )
        self.assertTrue(calls)
        self.assertTrue(all(c == "npx" for c in calls))


if __name__ == "__main__":
    unittest.main()
