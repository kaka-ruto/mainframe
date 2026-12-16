# secrets-ops MCP server

A dependency-free MCP server for allowlisted Infisical key provisioning. It is
read-only by default: `secrets_status` reports **key names and counts only** —
it never returns, logs, audits or emits a secret value or an auth token.

An opt-in, audited write profile adds `secrets_ensure` and `secrets_rotate`.
They never return values, refuse keys outside the allowlist, never overwrite an
existing key on ensure, and require an explicit confirmation on rotate.

## Runtime and install

Python 3 standard library only (`urllib`, `json`, `secrets`, ...). No pip/npm
install; Python 3 is present on macOS and dev-mf.

```sh
mcp/servers/secrets-ops/install.sh        # symlinks secrets_ops.py -> ~/.local/bin/secrets-ops
```

The executable resolves its own symlink, so `allowlist.json` stays in this
directory. Override paths with `SECRETS_OPS_ALLOWLIST` and
`SECRETS_OPS_AUDIT_LOG` (used by tests).

## Tools

| Tool | Profile | What it returns |
|---|---|---|
| `secrets_status({service, environment?, path?})` | always | allowlisted names, which are present/missing, counts. Defaults: `environment="prod"`, `path="/"`. |
| `secrets_ensure({service, key, value?, generate?, reason, trace_id, environment?, path?})` | write only | `{status: "created", ...}` metadata. Refuses to overwrite. |
| `secrets_rotate({service, key, value?, generate?, reason, trace_id, confirm, environment?, path?})` | write only | `{status: "updated", ...}` metadata. `confirm` must equal `key` or `rotate:<key>`, and the key must exist. |

`reason` and `trace_id` are required on writes and are recorded in the audit
log. If `value` is omitted and `generate: true`, a cryptographically strong
random value (`secrets.token_urlsafe(32)`) is generated **inside the server**;
it is sent to Infisical but never appears in tool output or the audit log.
Use the canonical `trace_id` / `X-Trace-Id` correlation key from
`skills/common/prod-debug/SKILL.md`.

Structured errors use caller-safe codes such as `SERVICE_NOT_ALLOWED`,
`KEY_NOT_ALLOWED`, `WRITES_DISABLED`, `REASON_REQUIRED`, `TRACE_ID_REQUIRED`,
`VALUE_REQUIRED`, `ALREADY_EXISTS`, `NOT_FOUND`, `CONFIRM_REQUIRED`,
`PROJECT_NOT_FOUND`, `UPSTREAM_ERROR`, `HTTP_FAILURE`. No token or value is
included in an error.

## Profiles and opt-in

Two MCP configs live in `agents/opencode/`:

- `mcp-secrets-ops.json` — read-only, enabled by default on both machines.
- `mcp-secrets-ops-write.json` — write profile, `enabled: false` in
  `mcp/registry.json` and disabled in `fleet/*.yml`. Even if a client launches
  it, the write tools are only advertised when `SECRETS_OPS_WRITES_ENABLED=true`.

Credentials are file references, never argv:

- read: `INFISICAL_PROD_CLIENT_ID` / `INFISICAL_PROD_CLIENT_SECRET`
- write: `INFISICAL_SECRETS_WRITER_CLIENT_ID` / `INFISICAL_SECRETS_WRITER_CLIENT_SECRET`

`{file:...}` refs are resolved by the server if the client did not expand them.
Auth is Universal Auth: `POST /api/v1/auth/universal-auth/login`. The host is
`INFISICAL_HOST_URL` (default `https://vault.anywaye.com`).

## Allowlist

`allowlist.json` maps service slug → `{project, keys}`. Unlisted services and
keys are refused. `"keys": ["*"]` reports all discovered key **names** for a
service (still refuses every key on writes). Add a service by adding an entry;
the project slug must be visible to the identity in use. Point at a private
copy with `SECRETS_OPS_ALLOWLIST` if you need machine-specific keys.

The `ops` service maps to the **dedicated Infisical project `ops`** (slug
`ops`) with keys `client_id` / `client_secret`. Ops diagnostics credentials
must live there — never in `agent-vault`, which is an unrelated project used
by the read-only `mainframe-agents` identity.

## Audit log

Every status/write call appends one JSON object to
`~/.local/state/secrets-ops/audit.jsonl` (mode `0600`, parent `0700`) with:
`timestamp`, `action`, `service`, `environment`, `path`, `key`, `actor`,
`reason`, `trace_id`, `outcome`, `server`. It never contains a value, client
secret or token. Override the path with `SECRETS_OPS_AUDIT_LOG`; set the actor
with `SECRETS_OPS_ACTOR` (defaults to the OS user).

## API paths (verified against installed @infisical/mcp source)

- login: `POST /api/v1/auth/universal-auth/login` `{clientId, clientSecret}`
- projects: `GET /api/v1/workspace` → `workspaces[].{id,slug,name}`
- list: `GET /api/v4/secrets` (`projectId`, `environment`, `secretPath`)
- create: `POST /api/v4/secrets/<name>` (`secretValue`, ...)
- update: `PATCH /api/v4/secrets/<name>` (`secretValue`, ...)

On a self-hosted instance that only serves the raw v3 routes, a 404 on v4
falls back to `/api/v3/secrets/raw[/<name>]` with `workspaceId`.

## Tests

```sh
python3 -m unittest discover -s mcp/servers/secrets-ops/tests -v
```

The suite spawns the real server, speaks stdio JSON-RPC to it, and points it at
a local fake Infisical HTTP server. No live writes, no real credentials.