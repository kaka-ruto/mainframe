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

## Servers in the registry

| Server | Kind | Origin |
|---|---|---|
| `browse` | local | real Chrome via the browse relay |
| `chrome-devtools` | local | chrome-devtools-mcp@1.17.0 (attach to Chrome-Debug profile; Mac-only) |
| `bitwarden` | local | Bitwarden vault wrapper |
| `web-fetch` | local | anywaye/web-fetch |
| `web-search` | local | anywaye/web-search |
| `cve-now` | remote | `https://mcp.cve.now/mcp` |
| `cloudflare` | remote OAuth | `https://mcp.cloudflare.com/mcp` |
| `cloudflare-docs` | remote | `https://docs.mcp.cloudflare.com/mcp` |
| `baku` | local | headless Blender 5.3 via the `ba` CLI/MCP (scene builds, edits, renders; pooled) |
| `secrets-ops` | local | dependency-free allowlisted Infisical metadata (read-only, default-on) |
| `secrets-ops-write` | local | opt-in audited writes to the same allowlist (disabled by default) |

`infisical` is also in the registry but is not in `config.json`: its
per-server config carries `{{secret:...}}` placeholders, which `mf mcp apply`
does not resolve. Keep it disabled until the four Infisical secrets are
available.

### secrets-ops profiles

`secrets-ops` is an OpenCode-only pair (like `infisical-prod` and
`argo-writer`) with configs under `agents/opencode/mcp-secrets-ops*.json`:

- `secrets-ops` — **enabled by default on both machines**. Exposes only
  `secrets_status`: allowlisted key *names*, which are present/missing, and
  counts. Never prints values. Uses the existing scoped prod read identity
  (`INFISICAL_PROD_CLIENT_ID/SECRET`).
- `secrets-ops-write` — **disabled by default** in `mcp/registry.json` and in
  `fleet/*.yml`, exactly like `argo-writer`. Adds `secrets_ensure` and
  `secrets_rotate`, which require `reason` + `trace_id`, enforce the
  allowlist, never overwrite, and return metadata only. The server itself only
  advertises write tools when `SECRETS_OPS_WRITES_ENABLED=true`, and all calls
  append to `~/.local/state/secrets-ops/audit.jsonl` (0600, no values). It uses
  the separate writer credentials
  `INFISICAL_SECRETS_WRITER_CLIENT_ID/SECRET`, whose names are registered in
  `secret-refs/machine.conf`. Bootstrap and safety rules:
  `docs/infisical-agent-write-access.md` and
  `mcp/servers/secrets-ops/README.md`.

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

`chrome-devtools` is deliberately a **local, Mac-only** MCP, not an Executor
bridge: browser control is host-bound and sensitive, and an Executor bridge would
let any connected machine drive this Mac's Chrome. It runs in **attach mode**:
the server (`chrome-devtools-mcp@1.17.0`) connects with `--browserUrl
http://127.0.0.1:9222` to a dedicated Chrome launched by the `chrome-debug`
helper. That browser uses a **separate profile** at `~/Library/Application
Support/Google/Chrome-Debug` — never the everyday default Chrome profile,
because Chrome refuses remote debugging on its default user-data-dir. You log in
once in that profile; the MCP then sees its real tabs, so treat everything it
reads as sensitive and do not broaden its access beyond this Mac.

Run `chrome-debug` before starting a browser task. It checks `127.0.0.1:9222`
first and reports "already running" instead of launching a duplicate; when no
listener is present it starts Chrome-Debug with `--remote-debugging-port=9222`
and `--no-first-run`. `install.sh` links the helper to
`~/.local/bin/chrome-debug`. If port 9222 is not listening, the server fails to
connect until you run the helper. On a VPS attach mode would need headless
Chrome, so the server stays disabled by default on dev-mf. Executor is not
involved.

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
