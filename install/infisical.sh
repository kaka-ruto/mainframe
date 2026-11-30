#!/usr/bin/env bash
set -e
# Install & configure Infisical for agent secret brokering (self-hosted).
# Runs mf secrets setup-infisical which handles docker, bootstrap, project,
# service token, secret push, and MCP wiring.
if command -v mf >/dev/null 2>&1; then
  mf secrets setup-infisical
else
  echo "mf not found; skipping Infisical setup"
fi
