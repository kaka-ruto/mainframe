#!/usr/bin/env python3
"""Minimal read-only MCP wrapper around the Agent Reach CLI.

Agent Reach 1.6.1 removed its own MCP server; this wrapper exposes its read-only
CLI as MCP tools so it can be imported into Executor over HTTP via supergateway.
No credentials are handled here: platform logins stay in Agent Reach's own browser.
"""
import json
import os
import subprocess

from mcp.server.mcpserver import MCPServer

BIN = os.environ.get("AGENT_REACH_BIN", "agent-reach")
# Read commands only. Anything that installs, logs in, configures, updates or
# un-installs is refused; those must be run by the human on the machine.
READ_COMMANDS = {
    "channels", "read", "search", "status", "doctor", "help",
    "github", "web", "v2ex", "bilibili", "youtube", "xiaohongshu",
    "xueqiu", "boss", "xiaoyuzhou", "linkedin", "reddit", "twitter",
    "facebook", "instagram",
}
DENY_WORDS = {"add", "login", "logout", "configure", "update", "install", "uninstall", "remove", "enable", "disable", "setup"}

mcp = MCPServer(name="Agent Reach")


def _run(args: list[str], timeout: int = 120) -> str:
    if not args:
        return json.dumps({"ok": False, "error": {"code": "BAD_INPUT", "message": "no command given"}})
    if args[0] in DENY_WORDS or any(word in DENY_WORDS for word in args[1:]):
        return json.dumps({
            "ok": False,
            "error": {
                "code": "SETUP_REQUIRED",
                "message": "setup and login commands are not available through MCP",
                "hint": "Ask the user to run the command in a terminal on this machine, e.g. agent-reach add twitter or agent-reach login twitter. Then retry the read-only tool.",
            },
        })
    if args[0] not in READ_COMMANDS:
        return json.dumps({"ok": False, "error": {"code": "BAD_INPUT", "message": "command not allowed"}})
    try:
        proc = subprocess.run([BIN, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return json.dumps({"ok": False, "error": {"code": "TIMEOUT", "message": "agent-reach timed out"}})
    output = proc.stdout.strip()
    if proc.returncode != 0 and not output:
        return json.dumps({"ok": False, "error": {"code": "CLI_FAILED", "message": proc.stderr.strip()[-1000:]}})
    return output[:100_000]


@mcp.tool()
def channels() -> str:
    """List Agent Reach channels and their available read-only actions."""
    return _run(["channels"])


@mcp.tool()
def read(url: str) -> str:
    """Read a URL with Agent Reach, picking the right channel automatically."""
    return _run(["read", url])


@mcp.tool()
def search(channel: str, query: str, limit: int = 5) -> str:
    """Search one Agent Reach channel (e.g. github, web, v2ex, bilibili)."""
    return _run([channel, "search", query, "--limit", str(limit)])


@mcp.tool()
def run(args: list[str]) -> str:
    """Run any read-only Agent Reach command, e.g. ['youtube', 'transcript', '<url>']."""
    return _run(args)


if __name__ == "__main__":
    mcp.run(transport="stdio")