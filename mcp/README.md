# MCP servers

One list of MCP servers, applied to every agent on the machine.

- `config.json` — the canonical, agent-neutral server list (ZCode shape).
- Each fleet machine in `fleet/*.yml` may narrow this list with `mcp.disabled`
  (or `mcp.enabled` as a whitelist); `mf mcp enabled` resolves it for the
  current host, and servers not enabled are written to OpenCode with
  `disabled: true`.
- `registry.json` — what `mf mcp` lists, installs, enables and tests. Each
  enabled entry points at a per-server `config.json` under `servers/`.
- `servers/<name>/` — install script plus the server definition `mf mcp apply`
  reads.
- `../agents/opencode/bin/sync-mcp` — the OpenCode half (see below).

## The seven servers

| Server | Kind | Origin |
|---|---|---|
| `browse` | local | real Chrome via the browse relay |
| `bitwarden` | local | Bitwarden vault wrapper |
| `web-fetch` | local | anywaye/web-fetch |
| `web-search` | local | anywaye/web-search |
| `cve-now` | remote | `https://mcp.cve.now/mcp` |
| `cloudflare` | remote OAuth | `https://mcp.cloudflare.com/mcp` |
| `cloudflare-docs` | remote | `https://docs.mcp.cloudflare.com/mcp` |

`infisical` is also in the registry but is not in `config.json`: its
per-server config carries `{{secret:...}}` placeholders, which `mf mcp apply`
does not resolve. Keep it disabled until the four Infisical secrets are
available; it is not part of the default seven.

## Applying

```sh
mf mcp install --all          # install local server binaries (where there is an install script)
mf mcp test --all             # check they answer an MCP handshake
mf mcp apply                  # ZCode, Claude and Codex configs
agents/opencode/bin/sync-mcp         # OpenCode config
```

`mf mcp apply` has no OpenCode branch, and its `stdio` shape is not OpenCode
V2's shape (`local` plus a command array). `agents/opencode/bin/sync-mcp` reads
`config.json` and merges the result into `~/.config/opencode/opencode.json`,
which is where OpenCode V2 actually keeps its global MCP servers — not
`~/.config/opencode/mcp.json`. It preserves unrelated settings and any
OpenCode-specific per-server keys (`cwd`, `pool`, `environment`, `timeout`,
`protocol`, `headers`, `oauth`) and leaves servers it does not own alone.

`agents/opencode/bin/sync-mcp --check` exits 1 if the live config would change; use
it after changing this directory.

`browse` is Mac-only (it needs your Chrome extension) and `bitwarden` is Mac-only
by default (human secrets); both are disabled on dev-mf. `web-fetch` and
`web-search` pin `protocol: 2026-07-28` to match their MCP handshake. `web-fetch`
works headless for static pages; its JS-rendering tier needs `browser-api` with
a paired desktop Chrome, so it is unavailable on dev-mf.

Config changes apply live in OpenCode — no restart. Remotes with OAuth need
one sign-in through `/mcps`; `cloudflare` will show as needing authentication
until then. `bitwarden` needs `BW_SESSION` in the agent's environment to do
anything useful.

## Adding a server

1. Add its definition to `config.json`.
2. Add a registry entry and a `servers/<name>/config.json` (the shape
   `mf mcp apply` reads: `type`, `command`, `args`, `env` for local; `type` and
   `url` for remote).
3. Add an `install.sh` when there is something to install.
4. Run `agents/opencode/bin/sync-mcp --check` and `mf mcp test <name>`.
