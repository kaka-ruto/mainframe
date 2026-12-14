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

## Reboot persistence

`services/executor.yml` calls `executor service start` (the CLI's idempotent
background-server command) as a user service; `services/executor-bridges.yml`
starts the bridges after it. Both are enabled for `dev-mf` in `fleet/dev.yml`.
`mf apply services` installs the native
units (systemd user units on Linux, a LaunchAgent on macOS).

```sh
mcp/servers/executor/persist.sh   # apply units, ensure lingering, show status
```

No secrets are in these declarations: bridge credentials stay behind
`{file:...}` / `{env:...}` refs in `bridges.json`. On Linux the local user
must have lingering enabled so the user manager starts at boot; `persist.sh`
does that idempotently when systemd is present.


## Bare `executor` on every machine

`mcp/servers/executor/ensure-path.sh` installs a `/usr/local/bin/executor`
wrapper so the CLI resolves in a minimal environment (desktop app, SSH without
a profile, cron, scripts) regardless of where npm/mise put it. Run it after
upgrading the CLI; `bootstrap.sh` does it automatically.
