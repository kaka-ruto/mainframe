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

# browser-api fallback: use the user's real Chrome session when Reach needs a
# dedicated browser login. No credentials are handled here.
import time
import urllib.parse
import urllib.request

BROWSER_API = "http://127.0.0.1:" + os.environ.get("BROWSER_API_PORT", "19999")


def _browser_api(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        BROWSER_API + path, data=data,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())
    except Exception as exc:
        return {"ok": False, "error": "browser-api: " + str(exc)}


def _browser_read(url):
    """Read a page through browser-api's real Chrome session, then close the tab."""
    opened = _browser_api("/tabs", {
        "client": "reach", "action": "open", "url": url, "timeout_ms": 30000,
    })
    tabs = opened.get("tabs") or []
    if not opened.get("ok") or not tabs:
        return opened
    tab_id = tabs[0]["tab_id"]
    try:
        waited = _browser_api("/wait_for", {
            "client": "reach", "tab_id": tab_id,
            "selector": "[data-testid='primaryColumn']", "timeout_ms": 15000,
        })
        _browser_api("/wait_for", {
            "client": "reach", "tab_id": tab_id,
            "selector": "[data-testid='tweet']", "timeout_ms": 20000,
        })
        evaluated = {"ok": False, "error": "no eval attempts"}
        for attempt in range(4):
            evaluated = _browser_api("/eval", {
                "client": "reach", "tab_id": tab_id,
                "expression": "(document.body && document.body.innerText || '').slice(0, 20000)",
                "timeout_ms": 30000,
            })
            if evaluated.get("ok"):
                break
            time.sleep(1)
        text = evaluated.get("value") or ""
        return {"ok": True, "text": text, "source": "browser-api", "url": url}
    finally:
        _browser_api("/tabs", {"client": "reach", "action": "close", "tab_id": tab_id})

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


@mcp.tool()
def x_read(url: str) -> str:
    """Read an x.com URL through the user's real Chrome (no Reach login needed)."""
    if not url.startswith(("https://x.com/", "https://twitter.com/")):
        return json.dumps({"ok": False, "error": {"code": "BAD_INPUT", "message": "x.com URL required"}})
    return json.dumps(_browser_read(url))


@mcp.tool()
def x_profile(username: str) -> str:
    """Read a public X profile through the user's real Chrome session."""
    return json.dumps(_browser_read("https://x.com/" + username.lstrip("@")))


@mcp.tool()
def x_search(query: str, limit: int = 5) -> str:
    """Search X through the user's real Chrome session, then read the result page."""
    url = "https://x.com/search?q=" + urllib.parse.quote(query) + "&src=typed_query"
    result = _browser_read(url)
    if result.get("ok"):
        result["limit"] = limit
    return json.dumps(result)

if __name__ == "__main__":
    mcp.run(transport="stdio")