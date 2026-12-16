#!/usr/bin/env python3
"""Wiring/config checks for the secrets-ops MCP profiles.

Run: python3 -m unittest discover -s mcp/servers/secrets-ops/tests -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
REGISTRY = REPO / "mcp" / "registry.json"
READ_PROFILE = REPO / "agents" / "opencode" / "mcp-secrets-ops.json"
WRITE_PROFILE = REPO / "agents" / "opencode" / "mcp-secrets-ops-write.json"
MACHINE_CONF = REPO / "secret-refs" / "machine.conf"
SYNC = REPO / "agents" / "opencode" / "bin" / "sync-mcp"
SYNC_TEST = REPO / "agents" / "opencode" / "bin" / "test_sync_mcp.py"


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads(REGISTRY.read_text())["servers"]

    def test_both_entries_registered_with_correct_flags_and_paths(self):
        self.assertIn("secrets-ops", self.registry)
        self.assertIn("secrets-ops-write", self.registry)
        read, write = self.registry["secrets-ops"], self.registry["secrets-ops-write"]
        self.assertTrue(read["enabled"])
        self.assertFalse(write["enabled"])
        for entry in (read, write):
            self.assertEqual(entry["type"], "stdio")
            self.assertTrue((REPO / entry["config"]).exists())
            self.assertTrue((REPO / entry["install"]).exists())
        self.assertEqual(read["config"], "agents/opencode/mcp-secrets-ops.json")
        self.assertEqual(write["config"], "agents/opencode/mcp-secrets-ops-write.json")
        self.assertTrue(set(read["secrets"]) <= {
            "infisical-prod-client-id", "infisical-prod-client-secret"})
        self.assertIn("infisical-secrets-writer-client-id", write["secrets"])
        self.assertIn("infisical-secrets-writer-client-secret", write["secrets"])

    def test_ops_service_targets_dedicated_ops_project(self):
        allow = json.loads((REPO / "mcp/servers/secrets-ops/allowlist.json").read_text())
        self.assertEqual(
            allow["services"]["ops"],
            {"project": "ops", "keys": ["client_id", "client_secret"]},
        )
        self.assertNotEqual(allow["services"]["ops"]["project"], "agent-vault")

    def test_fleet_disables_write_profile_on_both_machines(self):
        fleet = (REPO / "fleet" / "dev.yml").read_text()
        self.assertIn("secrets-ops-write", fleet)
        # one disabled list per machine
        self.assertEqual(fleet.count("secrets-ops-write"), 2)

    def test_machine_conf_has_only_writer_names(self):
        lines = [line.strip() for line in MACHINE_CONF.read_text().splitlines()]
        self.assertIn("INFISICAL_SECRETS_WRITER_CLIENT_ID", lines)
        self.assertIn("INFISICAL_SECRETS_WRITER_CLIENT_SECRET", lines)
        for line in lines:
            if line and not line.startswith("#"):
                self.assertNotIn("=", line)


class ProfileTests(unittest.TestCase):
    def read(self, path):
        return json.loads(path.read_text())["mcp"]["servers"]

    def test_read_profile_has_no_write_flag_or_writer_creds(self):
        spec = self.read(READ_PROFILE)["secrets-ops"]
        self.assertEqual(spec["type"], "local")
        self.assertTrue(isinstance(spec["command"], list) and spec["command"])
        env = spec["environment"]
        self.assertNotIn("SECRETS_OPS_WRITES_ENABLED", env)
        self.assertFalse(any("WRITER" in k for k in env))
        self.assertEqual(env["INFISICAL_HOST_URL"], "https://vault.anywaye.com")
        self.assertIn("{file:~/.config/secrets/INFISICAL_PROD_CLIENT_ID}",
                      env["INFISICAL_PROD_CLIENT_ID"])

    def test_write_profile_is_opt_in_with_writer_creds(self):
        spec = self.read(WRITE_PROFILE)["secrets-ops-write"]
        env = spec["environment"]
        self.assertEqual(env["SECRETS_OPS_WRITES_ENABLED"], "true")
        self.assertIn("{file:~/.config/secrets/INFISICAL_SECRETS_WRITER_CLIENT_ID}",
                      env["INFISICAL_SECRETS_WRITER_CLIENT_ID"])
        self.assertIn("{file:~/.config/secrets/INFISICAL_SECRETS_WRITER_CLIENT_SECRET}",
                      env["INFISICAL_SECRETS_WRITER_CLIENT_SECRET"])


class SyncTests(unittest.TestCase):
    def run_sync(self, args=()):
        td = tempfile.TemporaryDirectory()
        root = Path(td.name)
        env = os.environ.copy()
        env["OPENCODE_CONFIG"] = str(root / "opencode.json")
        env["HOME"] = str(root)
        proc = subprocess.run(
            [sys.executable, str(SYNC), *args], cwd=REPO, env=env,
            text=True, capture_output=True, timeout=60,
        )
        return td, proc, root / "opencode.json"

    def test_sync_emits_enabled_read_and_disabled_write(self):
        td, proc, target = self.run_sync()
        with td:
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            servers = json.loads(target.read_text())["mcp"]["servers"]
            read, write = servers["secrets-ops"], servers["secrets-ops-write"]
            self.assertFalse(read["disabled"])
            self.assertTrue(write["disabled"])
            self.assertNotIn("SECRETS_OPS_WRITES_ENABLED", read["environment"])
            self.assertEqual(write["environment"]["SECRETS_OPS_WRITES_ENABLED"], "true")
            rendered = target.read_text()
            self.assertNotIn("{file:~/", rendered, "file refs must be expanded at sync time")
            self.assertIn("{file:" + str(target.parent) + "/.config/secrets/",
                          rendered)

    def test_sync_check_is_clean_after_sync(self):
        td, first, target = self.run_sync()
        with td:
            self.assertEqual(first.returncode, 0, first.stderr)
            env = os.environ.copy()
            env["OPENCODE_CONFIG"] = str(target)
            env["HOME"] = str(target.parent)
            check = subprocess.run(
                [sys.executable, str(SYNC), "--check"], cwd=REPO, env=env,
                text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            self.assertIn("in sync", check.stdout)

    def test_repo_sync_regression_suite_passes(self):
        proc = subprocess.run(
            [sys.executable, str(SYNC_TEST), "-v"], cwd=REPO,
            text=True, capture_output=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OK", proc.stderr + proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)