# Safe write-capable Infisical access for agents

Date: 2026-12-15
Status: Design plus implemented read/write tooling (`secrets-ops`, see §6). No live Infisical writes, cluster mutation or production credential changes were performed here.
Scope: prod Infisical (vault.anywaye.com), dev-mf and any dev machine; kaka-ruto/mainframe docs

This document records the current prod Infisical state so agents stop treating the
read-only `mainframe-agents` identity as a broken setup, and proposes a safe path
for the rare case where an agent genuinely needs to create a secret.

## 1. Current state (confirmed 2026-12-15; all IDs below are non-secret identifiers)

- Prod instance: `https://vault.anywaye.com`, org "Anywaye", id
  `c8e73139-0522-48e2-8332-17513af4a4d0`. Self-hosted prod (k8s namespace
  `infisical`, Infisical + Redis). Human admin login is `kaka@anywaye.com`,
  password in Bitwarden item "anywaye-prod observability (unified)". The Infisical
  CLI admin profile `vault-prod` still exists but was logged out after setup.
- Project **agent-vault**, id `29a4adbe-c995-4b8a-8cbe-29e0a5eaf922`, envs
  dev/staging/prod, currently empty. Machine identity **mainframe-agents**, id
  `f06f38c5-ec36-458c-9646-b3905f11967a`: Universal Auth, org role "no access",
  **Viewer on agent-vault only**. This is the identity behind the prod MCP:
  `agents/opencode/mcp-infisical-prod.json` sets
  `INFISICAL_ENABLED_TOOLS=list-projects,list-secrets,get-secret,list-folders`,
  with credentials read from `{file:~/.config/secrets/INFISICAL_PROD_CLIENT_ID}`
  and `{file:~/.config/secrets/INFISICAL_PROD_CLIENT_SECRET}` (0600 files,
  registered by name only in `secret-refs/machine.conf`).
- Project **kawibot**, id `162f1869-df95-4cc7-b071-da190709be23`, slug `kawibot`,
  env `prod`, **9 populated secret keys**. The External Secrets setup is
  **already complete**: identity **eso-data-engine**, id
  `cd7f86b2-b7a8-4684-bd7c-0dc78e07786b`, uses Kubernetes Auth (host
  `https://kubernetes.default.svc`, namespace `external-secrets`, service
  account `external-secrets`) and is Viewer on kawibot. **mainframe-agents is
  also Viewer on kawibot.** Do not re-provision this project, identity, or its
  keys.
- The local Infisical on `127.0.0.1:8090` (`agents/opencode/mcp-infisical.json`)
  is a separate dev machine store; it is not the prod vault. Do not conflate the
  two when diagnosing access.
- Sources for the state above: `~/code/anywaye/notes/infrastructure/infisical.md`
  on dev-mf (private operator note) and the 2026-12-15 entries in
  `memory/projects/anywaye/mainframe.md`. This doc records identifiers and
  shape only; no secret values, passwords, tokens, or client secrets.

## 2. Why `mainframe-agents` can inspect but cannot write

The identity has three independent, intentional limits:

1. Org role **"no access"** — it has no org-wide rights; its only grant is the
   Viewer role on agent-vault (and Viewer on kawibot). Viewer is read-only: no
   create/update/delete of secrets, projects, or identities.
2. MCP tool allowlist — `agents/opencode/mcp-infisical-prod.json` exposes only
   four read tools, so even a misconfigured server cannot issue a write tool.
3. Credentials are a machine identity's Universal Auth pair, not an admin
   session. Old Bitwarden tokens from the dev instance ("Boax Infisical machine
   identity token (dev)", "Boax agent-vault identity") return 403/401 against
   prod for the same reason — they are stale dev credentials, not a login bug.

Therefore "only agent-vault is visible and I cannot create anything" is the
expected, correct result. Retrying, re-authenticating, or hunting for admin
credentials will not change it. Enlarging `mainframe-agents` would break the
read-only boundary that makes it safe to expose to every agent — do not do it.

## 3. Options for enabling writes

| Option | What it does | Scope / blast radius | When to use |
|---|---|---|---|
| A. Human/UI break-glass | Admin signs in at `https://vault.anywaye.com` and makes the change by hand | Admin session, human-supplied; no agent credentials | One-off writes, especially the first change or anything near existing keys |
| B. Dedicated fleet write identity (recommended) | Create a **new** Universal Auth identity, org role "no access", with a project-level write role on only the projects named in the `secrets-ops` allowlist (kawibot is the first one) | Explicit projects; existing identities untouched | Repeatable agent writes via `secrets-ops-write` |
| C. Scoped MCP write profile (pairs with B) | `secrets-ops-write`, disabled by default, with an allowlist, required reason/trace_id, no-overwrite, confirm and an append-only audit | Only on machines that opt in | Giving an agent write tools without widening the default read-only profile |
| D. GitOps / ops paths | Put non-secret config in git → Argo CD; use the ops MCP for prod reads/remediation | No Infisical write credential at all | Manifests, ESO `ExternalSecret` specs, non-secret config values |

Rejected on purpose: sharing the admin password with an agent; granting project
Admin (or any write role) to `mainframe-agents`; making any machine identity an
org admin; printing secret values "just to check"; deleting or overwriting
existing keys as part of setup. House rules: `skills/common/dev-mf/SKILL.md`
(never include secret values, reference Bitwarden items by name; prod SSH is
prohibited without written permission, so use Argo/ops instead),
`mcp/registry.json` (`argo-writer` is the existing opt-in write-profile
precedent: `enabled: false` by default), and `secret-refs/machine.conf`
(names only, materialized to 0600 files; `INFISICAL_AGENT_TOKEN` stays
machine-local).

## 4. Recommended path: B + C, with A as break-glass and D for config

### 4.1 Human/UI break-glass (Option A)

1. Read the password without displaying it: export a 0600 Bitwarden session file
   (`bw unlock --raw > ~/.config/bitwarden-session && chmod 600
   ~/.config/bitwarden-session`, per `memory/projects/anywaye/sops.md`) and pipe
   `bw get password "anywaye-prod observability (unified)"` into the clipboard
   or the login prompt. Never type it into chat, a command argument, a shell
   history entry, a doc, or a commit.
2. Sign in at `https://vault.anywaye.com` as `kaka@anywaye.com` and make the
   single change in the UI. The `vault-prod` CLI admin profile has no session;
   if the CLI is preferred, run `infisical login --help` first and use the
   documented non-interactive flags with the password piped via stdin — never
   as an argument.
3. Sign out when done. Admin access stays with the human; agents never receive
   it.

### 4.2 Create the least-privilege write identity (Option B) — for a future, approved change

The concrete first instance below is kawibot, but this is the fleet writer
pattern generalised in §6: one Universal Auth identity, org role "no access",
with project-level write grants only on projects listed in the `secrets-ops`
allowlist. Keep it additive; never grant org admin.

All steps below are **non-secret**. Do this in the UI, or via the API with an
admin bearer token held only in the admin's own environment
(`INFISICAL_ADMIN_TOKEN`, never written to a repo or a shared file). Check the
exact endpoint and payload against the instance's `/api/docs` before executing:
this instance is self-hosted and flag names have changed across releases.

1. Create identity `kawibot-secrets-writer` (suggested name): org role
   **"no access"**, auth method **Universal Auth**. UI: Settings → Identities →
   Add. API shape:

   ```sh
   HOST=https://vault.anywaye.com
   curl -fsS -X POST "$HOST/api/v1/identities" \
     -H "Authorization: Bearer ${INFISICAL_ADMIN_TOKEN}" \
     -H 'Content-Type: application/json' \
     -d '{"name":"kawibot-secrets-writer","role":"no-access"}'
   ```

2. Configure Universal Auth for that identity and capture the one-time client ID
   and client secret directly into 0600 files — extract from the response with
   `jq` so the value is never echoed:

   ```sh
   umask 077
   curl -fsS -X POST "$HOST/api/v1/identities/${NEW_IDENTITY_ID}/universal-auth/client-secrets" \
     -H "Authorization: Bearer ${INFISICAL_ADMIN_TOKEN}" \
     -H 'Content-Type: application/json' | \
     jq -r '.clientId'      > ~/.config/secrets/INFISICAL_SECRETS_WRITER_CLIENT_ID
   # client secret: re-run the one-time endpoint and extract '.clientSecret' the same way
   #   -> ~/.config/secrets/INFISICAL_SECRETS_WRITER_CLIENT_SECRET
   chmod 600 ~/.config/secrets/INFISICAL_SECRETS_WRITER_*
   ```

   `NEW_IDENTITY_ID` is the id returned by step 1 (a non-secret UUID). If the
   UI only shows the client secret once, copy it straight into the 0600 file
   with `umask 077` set; do not paste it into chat or a terminal transcript.

3. Grant the new identity the **project Admin** role on kawibot **only**.
   UI: project kawibot → Access Control → add identity → project-level Admin
   (confirm the exact role label in this instance). API shape:

   ```sh
   curl -fsS -X POST \
     "$HOST/api/v1/projects/162f1869-df95-4cc7-b071-da190709be23/identities" \
     -H "Authorization: Bearer ${INFISICAL_ADMIN_TOKEN}" \
     -H 'Content-Type: application/json' \
     -d "{\"identityId\":\"${NEW_IDENTITY_ID}\",\"role\":\"admin\"}"
   ```

   Never grant org admin, and never add this identity to projects other than
   kawibot. `mainframe-agents` (Viewer) and `eso-data-engine` (Kubernetes
   Auth, Viewer) must remain exactly as they are — additive only.

4. Back up the Universal Auth pair in Bitwarden as a secure note named
   "Infisical prod write identity — fleet writer". Store values through the
   Bitwarden UI/CLI from the 0600 files; never put them in a doc, prompt, commit,
   or shell argument. `secret-refs/machine.conf` already lists only the two
   **names** `INFISICAL_SECRETS_WRITER_CLIENT_ID` /
   `INFISICAL_SECRETS_WRITER_CLIENT_SECRET`; as with
   `INFISICAL_AGENT_TOKEN`, prefer per-machine credentials when independent
   revocation matters, and keep the canonical store free of machine-local
   tokens.

5. Verify read-only first: with a write-capable profile (4.3), confirm
   `list-projects` shows kawibot but **not** agent-vault, and `get-secret` works
   on a known key. Only then, with explicit approval, perform one additive
   `create-secret` of a clearly named throwaway key in kawibot/prod and confirm
   it in the UI. Do not update or delete any of the 9 existing keys.

### 4.3 Scoped MCP write profile (Option C) — implemented as `secrets-ops`

The implemented write profile is not a second `@infisical/mcp` instance: that
package's raw create/update tools can return secret values and have no
service allowlist or audit trail. Instead use the dependency-free
`mcp/servers/secrets-ops/secrets_ops.py` server (full details in §6 and
`mcp/servers/secrets-ops/README.md`):

- `agents/opencode/mcp-secrets-ops.json` — read-only, enabled by default.
- `agents/opencode/mcp-secrets-ops-write.json` — write profile, registered in
  `mcp/registry.json` with `"enabled": false` and disabled in `fleet/*.yml`,
  exactly like `argo-writer`. Enable it only on the machine that needs writes.

Leave the existing read-only `infisical-prod` profile enabled and unchanged.
The allowlist is the safety boundary: an unlisted service or key is refused,
and write tools are advertised only when `SECRETS_OPS_WRITES_ENABLED=true`.

### 4.4 GitOps / ops for non-secret config (Option D)

Non-secret config (ESO `ExternalSecret` specs, kustomize overlays, project and
env names) belongs in git and Argo CD; use the ops MCP
(`https://ops.anywaye.com/mcp`) for prod reads and reversible remediation.
This follows `skills/common/dev-mf/SKILL.md`: no prod SSH without written
permission, config changes through git → Argo sync. This path needs no new
Infisical credential and should be preferred whenever a write is not actually a
secret-value change.

### 4.5 Safety rules (apply to every option)

- Never print, echo, paste, or commit secret values, passwords, tokens, or
  client secrets. Use `{file:...}` refs and 0600 files; reference Bitwarden
  items by name only. `bin/check-secrets` / `hooks/pre-commit` guard commits;
  keep the guard enabled.
- Additive only: create new keys/identities; never overwrite or delete an
  existing key, identity, or grant as part of enablement.
- Do not alter `mainframe-agents` or `eso-data-engine`. No org admin role,
  no write grants outside kawibot.
- Keep the write MCP profile disabled by default; opt in per machine, and turn
  it back off after the task. Rotate/revoke the write identity's client secret
  if it is ever exposed, and keep the Bitwarden note current.
- This document and its commit contain no secret values. No Infisical writes,
  cluster mutations, config edits, pushes, or deploys were performed here.

## 5. What to tell an agent that reports "only agent-vault is visible"

> That is expected and not a blocker. The prod MCP uses `mainframe-agents`, a
> Universal Auth machine identity with org role "no access" and Viewer on
> agent-vault only; it is read-only by design. The data-engine ESO setup is
> already done — kawibot (project `162f1869-df95-4cc7-b071-da190709be23`, env
> prod) has 9 populated keys, and `eso-data-engine` already has Kubernetes Auth
> and Viewer on kawibot. Do not look for admin credentials or try to broaden the
> identity. If a write is genuinely required, stop and ask the human for the
> break-glass / scoped-write path in sections 3–4 and 6 of
> `docs/infisical-agent-write-access.md`.

## 6. Fleet writer identity and the `secrets-ops` server

This generalises §4 from "a write identity for kawibot" to one **fleet writer**
whose blast radius is decided by an explicit allowlist, plus a separate
**shared ESO reader**. The server is
`mcp/servers/secrets-ops/secrets_ops.py`; its design and tests are in
`mcp/servers/secrets-ops/README.md`. This section records identifiers and
shape only — no secret values, and no identities or secrets were created here.

### 6.1 Bootstrap the writer identity (founder / human break-glass)

1. Create a Universal Auth identity named `infisical-secrets-writer`, org role
   **"no access"**. Do not make it an org admin. Use the UI (Settings →
   Identities → Add) or the `POST /api/v1/identities` shape in §4.2 with an
   admin token held only in the admin's own environment.
2. Configure Universal Auth and capture the one-time client ID and secret
   directly to `~/.config/secrets/INFISICAL_SECRETS_WRITER_CLIENT_ID` and
   `..._CLIENT_SECRET` with `umask 077` / mode 0600, extracting from the
   response with `jq` so values are never echoed. These are the two names
   registered in `secret-refs/machine.conf` and referenced by the write MCP
   config as `{file:...}` refs. They do **not** live in git, chat or argv.
3. Grant the identity a project-level write role (Admin) **only** on projects
   named in the `secrets-ops` allowlist. The `ops` service maps to the
   dedicated project `ops` (slug `ops`): its diagnostics keys `client_id`
   and `client_secret` must live there, **never** in `agent-vault`, which is
   an unrelated project used by the read-only `mainframe-agents` identity.
   Add other real projects (`kawibot`, `website`, ...) one at a time as
   services are onboarded in `mcp/servers/secrets-ops/allowlist.json`.
   Confirm the exact role label against this instance's `/api/docs`; the API
   shape is in §4.2. Additive only: never touch the grants of
   `mainframe-agents` or `eso-data-engine`.
4. Store the pair in Bitwarden as a secure note "Infisical prod write identity
   — fleet writer" from the 0600 files. Rotate/revoke it if it is ever exposed,
   and keep the note current.

### 6.2 Bootstrap the shared ESO reader identity

`eso-data-engine` (Kubernetes Auth, host `https://kubernetes.default.svc`,
namespace `external-secrets`, service account `external-secrets`, Viewer on
kawibot) already exists and must **not** be re-provisioned or widened. For any
new project whose secrets are delivered by External Secrets:

- create a dedicated shared reader identity (or reuse one fleet reader)
  using **Kubernetes Auth** bound to the `external-secrets` namespace and
  service account, with project-level **Viewer** on that project only;
- keep it strictly separate from the writer: ESO reads, the agent writes only
  through the opt-in `secrets-ops-write` profile. Never give the reader a
  write role or org-wide access, and never reuse the writer credential for ESO.

This preserves the existing read boundary: `mainframe-agents` (Universal Auth,
Viewer on agent-vault and kawibot) stays read-only for every agent by default.

### 6.3 Profiles, allowlist and audit

- `secrets-ops` (default-on) calls `secrets_status` with the existing
  `INFISICAL_PROD_CLIENT_*` read identity and returns key names/counts only.
- `secrets-ops-write` (opt-in, registry `enabled: false` and disabled in
  `fleet/*.yml`) uses `INFISICAL_SECRETS_WRITER_CLIENT_*` and advertises
  `secrets_ensure` / `secrets_rotate` only when
  `SECRETS_OPS_WRITES_ENABLED=true`. Both require `reason` and the canonical
  `trace_id`/`X-Trace-Id`; ensure refuses to overwrite, rotate requires
  `confirm`, and both return metadata only — never a value.
- `mcp/servers/secrets-ops/allowlist.json` maps service → `{project, keys}`.
  The `ops` service targets the dedicated project `ops` with keys
  `client_id` / `client_secret` — never `agent-vault`. An unlisted service
  or key is refused. `keys: ["*"]` reports discovered names for a service but
  still refuses every key for writes.
- Every status/write call appends an audit JSON object (timestamp, action,
  service, environment, path, key, actor, reason, trace_id, outcome) to
  `~/.local/state/secrets-ops/audit.jsonl`, mode 0600, parent 0700. It never
  contains a secret value, client secret or token.
- Route details were verified against the installed `@infisical/mcp` source
  (login `/api/v1/auth/universal-auth/login`, projects `/api/v1/workspace`,
  secrets `/api/v4/secrets` with raw-v3 fallback). Tests drive the real server
  over stdio against a local fake Infisical HTTP server — no live writes.