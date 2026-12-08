#!/usr/bin/env bash
set -euo pipefail
# Install the Agent Reach CLI from the local reference clone and the Python MCP SDK.
# The service itself runs read-only tools; logins are done by the human in Reach.
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="${AGENT_REACH_REPO:-$HOME/code/refs/Panniantong/Agent-Reach}"

[ -d "$REPO" ] || { echo "Agent Reach clone missing: $REPO" >&2; exit 1; }
pip3 install -q mcp
pip3 install -q -e "$REPO"
command -v agent-reach
python3 -c 'from mcp.server.mcpserver import MCPServer; print("mcp sdk ok")'