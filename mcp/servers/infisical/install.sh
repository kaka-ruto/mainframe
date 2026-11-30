#!/usr/bin/env bash
set -e

# Install Infisical CLI if missing
if ! command -v infisical >/dev/null 2>&1; then
  echo "Installing Infisical CLI..."
  if command -v brew >/dev/null 2>&1; then
    brew install infisical/get-cli/infisical
  else
    curl -1sLf 'https://dl.cloudsmith.io/public/infisical/infisical-cli/setup.deb.sh' | bash
    apt-get install -y infisical
  fi
fi

# Run full automated setup (docker, bootstrap, project, token, push, MCP wiring)
echo "Setting up Infisical (self-hosted)..."
mf secrets setup-infisical

echo "Infisical ready."
