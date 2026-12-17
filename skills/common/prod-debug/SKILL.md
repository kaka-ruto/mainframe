---
name: prod-debug
description: >-
  Standardize production bug investigation with read-only, account-scoped tooling. Use when a prod
  error, incident, or customer report needs correlation across Argo/ops status, GlitchTip, logs and
  traces, and service API state. Covers ops_api_get and bin/diag with diagnostics:read, trace_id
  correlation, redaction, and founder-only break-glass. No impersonation and no routine SSH.
---

# Prod debug runbook

Goal: explain a production bug with evidence and leave prod state unchanged. Read-only by default;
writes are founder break-glass. This skill follows the house rules in
`skills/common/app-mf/SKILL.md` (agent SSH is prohibited by default),
`skills/common/argo/SKILL.md` (GitOps-first, no prod SSH), and
`skills/common/kamal-prod-debugging/SKILL.md` (read-only, smallest blast radius).

## Non-negotiables

- **No impersonation.** Never log in as a customer or another user, never reuse someone else's
  token or session, and never "act as" an account to reproduce. Read account-scoped state with an
  explicit `account_id` and `reason`. If a bug truly needs a user session to reproduce, stop and
  hand a safe reproduction plan to a human.
- **No routine SSH, kubectl or exec on prod.** The ops gateway is the agent path. If a step seems
  to require a shell on prod, stop and escalate (last section).
- **No secrets in chat, prompts, commits or files.** Credentials are file references, never argv or
  pasted values.
- **One correlation key.** Carry the same `trace_id` through every query in this runbook.

## Where to look

| Need | Surface |
|---|---|
| Deploy / health / drift | read-only `ops_gitops_status` + `argo` MCP |
| New errors and stack traces | GlitchTip MCP at `https://errors.anywaye.com/mcp/` |
| Logs | `ops_loki_query` (LogQL) |
| Traces | Tempo datasource in Grafana (read-only lookup by trace id) |
| Metrics | `ops_metrics_query` (PromQL) |
| Read-only DB state | `ops_db_query` (SELECT only) |
| Account-scoped service API state | `ops_api_get` MCP tool / `bin/diag` CLI, scope `diagnostics:read` |
| Required secret keys (names only) | read-only `secrets_status` MCP tool (`secrets-ops`), scoped to an allowlist |

Ops MCP is at `https://ops.anywaye.com/mcp`; use the claimed agent session already configured in
the MCP client. Do not mint, print or paste tokens yourself.

## Runbook

### 0. Capture the report

Record: affected `account_id`, service, symptom, UTC time window, and any `trace_id` the reporter
has. A `trace_id` comes from the `X-Trace-Id` response header or the `trace_id` field of a problem
document. Never ask for a password, token, DSN, or someone else's login. If there is no trace id,
find one in step 2.

### 1. Rule out a deploy problem first

1. `ops_gitops_status(namespace: "argocd")` — check the `applications`, `drifted`, `out_of_sync`
   and `unhealthy` counts.
2. With read-only `argo` MCP, confirm the target Application is `Synced` + `Healthy` at the
   expected revision.
3. If a migration or PreSync hook is involved, look for the Job with
   `ops_pods(namespace: "<svc>")` and `ops_pod_logs(namespace: "<svc>", name: "<pod>", tail: 200)`.

If drift, a bad revision or a failed migration explains the symptom, switch to
`skills/common/argo/SKILL.md` and stop investigating application logic here.

### 2. Find new errors in GlitchTip

Use the GlitchTip MCP at `https://errors.anywaye.com/mcp/`: list issues for the relevant project,
keep those first seen or last seen inside the window, then read the stack trace and event tags.
Take the `trace_id` from the event tags/context and note the affected account if present. This is
read-only triage — do not resolve, assign or mute issues.

### 3. Correlate on `trace_id`

- **Logs:** `ops_loki_query(query: '{app="<svc>"} |= "<trace-id>"', limit: 100)`. Adjust the label
  selector to the service's labels and keep the window tight.
- **Traces:** in Grafana's Tempo datasource, look up the trace by that id; follow spans across
  services to the first failing span and its error status.
- **DB:** `ops_db_query(database: "<svc>", sql: "SELECT ... WHERE trace_id = '<trace-id>' ORDER BY occurred_at DESC LIMIT 20")`
  on audit/event tables that carry `trace_id`. SELECT only, small LIMIT.
- If a service also emits `request_id` and it appears in the evidence, use it only as a secondary,
  service-local filter. Do not start a second cross-service correlation key.

### 4. Read account-scoped service API state

MCP tool:

```
ops_api_get(service="<svc>", path="/v1/<resource>?<query>", account_id="<account-id>", reason="<incident-or-ticket>", trace_id="<trace-id>")
```

CLI from the ops checkout on either dev machine:

```sh
cd <ops-checkout>
bin/diag --service <svc> --path /v1/<resource> --account-id <account-id> --reason "<incident-or-ticket>" --trace-id <trace-id>
```

`bin/diag --help` is authoritative for flags; they mirror the MCP inputs. `bin/diag` is the CLI
form of `ops_api_get`, not a separate or more privileged path.

Why this replaces ad-hoc SSH/kubectl for routine investigation:

- **GET only.** There is no write surface to misuse.
- **Fail-closed allowlist.** Service base URLs and readable path prefixes come from explicit config
  (`OPS_DIAG_ALLOWLIST`, default `{}`); the caller cannot supply a target URL.
- **Account-scoped, short-lived auth.** Scope is always `diagnostics:read`; `account_id` and
  `reason` are required; the token lives about five minutes and is minted from a file reference
  (`OPS_DIAG_TOKEN_SECRET_FILE`), never from argv or chat.
- **Correlated and audited.** The same `trace_id` goes into the mint request, the `X-Trace-Id`
  header and the audit entry (actor, account, service, path, reason, trace id, status).
- **Redacted output.** Responses are redacted before they reach the agent.

This gives a reproducible, scoped, audited read from either dev machine without prod credentials,
a kubeconfig, or an interactive shell.

### 4b. Secret provisioning (allowlisted, opt-in)

- `secrets_status({service, environment?, path?})` is always available and
  read-only: it returns the service's allowlisted key **names**, which are
  present/missing, and counts. It never returns, logs or audits a value. Use it
  to check which required keys exist before escalating — never ask a human to
  paste a value "just to check".
- `secrets_ensure` and `secrets_rotate` are **opt-in write tools** on the
  separate `secrets-ops-write` profile. They require `reason` and the same
  canonical `trace_id`, refuse keys outside the allowlist, never overwrite an
  existing key on ensure, and require `confirm` (the key or `rotate:<key>`)
  on rotate. They return metadata only, never the value. Treat any write as
  founder break-glass: stop and get approval first, then use the write profile
  on the machine that has opted in.
- Every call appends to `~/.local/state/secrets-ops/audit.jsonl` (mode 0600,
  parent 0700) with actor, service, env, path, key, reason, `trace_id`, outcome
  and timestamp — never a value, client secret or token. Use that audit trail
  when correlating a secret change on the same `trace_id`.
- Keep the no-impersonation and no-routine-SSH rules above: do not widen the
  read identity, do not reuse someone else's session, and do not shell into prod
  to read or change a secret. See `docs/infisical-agent-write-access.md` and
  `mcp/servers/secrets-ops/README.md`.

### 5. Redaction rules

- Safe to record: `trace_id`, UTC timestamps, status codes, counts, service/pod names, short stack
  frames, feature-flag state.
- Never output: tokens, API keys, DSNs, `Authorization`/`Cookie` headers, env var values, full
  connection strings, raw DB rows containing customer data, or full HTTP response bodies.
- Use `ops_env_check` to check whether a variable exists — it returns names only, never values.
- Use `secrets_status` to check required secret keys — it returns names/counts only, never values. Never request a value, client secret or token in a tool call, prompt, chat or audit note.
- If a tool returns sensitive data, stop. Do not paste it into chat, prompts, commits or files;
  re-query with a narrower path or use `ops_api_get`, which redacts.

### 6. Escalate / stop

- Reversible remediation (`ops_restart_deployment`, `ops_scale_deployment`, `ops_delete_pod`) only
  via ops MCP and only on explicit request or approval. Never as part of "just looking".
- SQL writes, migrations, arbitrary exec, secret/RBAC changes, node or infra changes and deploys
  are **founder break-glass only**. Stop, write down what you found, what you need, and how to
  automate it so the next investigation needs no shells; let the founder execute it.
- If an allowlist or scope denies a read, stop. Do not work around the denial with SSH, a
  different token or a kubeconfig.

## Naming decision (canonical)

- Canonical correlation key: **`trace_id`**. HTTP header: **`X-Trace-Id`** (case-insensitive on
  the wire).
- A problem document's body `trace_id` must equal its `X-Trace-Id` response header. Quote that
  value when opening an incident or support thread.
- Use `trace_id` everywhere: GlitchTip event tags, `ops_loki_query`, Tempo lookups, DB audit/event
  columns, and every `ops_api_get` / `bin/diag` call.
- `request_id` is **only** a per-service field if the service already emits it. Do not introduce
  it, rename it, or require it for cross-service correlation.
- Sources of truth: `identity/openapi/v1.yaml` and `courier/openapi.yaml` (service problem
  contracts), and the ops gateway `internal/diag/diag.go` (`Scope = "diagnostics:read"`,
  `TraceHeader = "X-Trace-Id"`, tool name `ops_api_get`).

## Portability / install

The source of this skill is `skills/common/prod-debug/SKILL.md` in the shared mainframe library.
The mainframe `sync.sh` copies `skills/common/*` into `~/.agents/skills/common/`, and the installed
set is listed in `~/.agents/skills/.mainframe-managed.json`. On either dev machine, pull the
library first, then sync or copy this one skill into the local install directory. Keep this file
free of machine-specific paths: a worktree on one machine and the canonical checkout on the other
must read the same instructions.