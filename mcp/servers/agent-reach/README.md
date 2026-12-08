# Agent Reach MCP wrapper

Agent Reach 1.6.1 removed its built-in MCP server; it is a read-only CLI plus a
skill. This wrapper exposes that CLI as MCP tools and is bridged to HTTP by
`mcp/servers/executor/bridges.sh` on port 4318, then imported as the Executor app
`Agent Reach` from `apps.json`.

- `channels()` — list channels and read-only actions
- `read(url)` — read a URL through Reach
- `search(channel, query, limit)` — search one channel
- `run(args)` — any read-only Reach command

Write commands (`add`, `login`, `configure`, `update`, `install`, `uninstall`,
`enable`, `disable`, `setup`) are refused. Platform logins stay in Reach's own
dedicated browser and must be performed by the user with `agent-reach login <channel>`.

`install.sh` installs the CLI from the local ref clone at
`~/code/refs/Panniantong/Agent-Reach` and the Python MCP SDK. No credentials are
stored here.