# Executor (local, no cloud)

Executor is an MCP gateway/app runtime. Apps cannot start local processes, so
stdio MCP servers are bridged to streamable HTTP with `supergateway` first.

## Code vs data

Scripts here are **generic**. Personal values live in the JSON data files:

- `apps.json` — app names and MCP URLs to install.
- `bridges.json` — stdio servers, ports, commands, env. Secrets/identifiers use `{file:...}` / `{env:...}` refs resolved at run time.
- `verify.json` — identifiers for the read-only smoke test.
- `mcp/config.json` / `mcp/registry.json` — the MCP entry and fleet enablement (mainframe convention).

`envFile` in the data files names the machine env file (default pattern:
`~/.config/mainframe/infisical.env`) that supplies `{env:...}` values.
Do not add account IDs, project IDs, ports, paths or tokens to the scripts.

## Use

```sh
mcp/servers/executor/bootstrap.sh    # install, bridge, deploy, sync agents
mcp/servers/executor/verify-apps.sh  # read-only smoke test of every app
```

Per-machine control: disable `executor` in `fleet/*.yml`, or use an Executor
scoped connection URL to exclude apps such as Browse on machines without a browser.