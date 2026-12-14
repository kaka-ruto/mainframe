---
name: argo
description: Use when diagnosing Argo CD sync/health or changing deployed services — read-only Argo + ops_gitops_status, GitOps-first deploys, and the opt-in approval-gated argo-writer profile.
---

# Argo CD operations

Argo CD (https://argo.anywaye.com) is the GitOps control plane for the k3s prod
substrate. Git is the source of truth; Argo syncs. Diagnose read-only by default
and change prod through git, not through the Argo API. **No prod SSH.**

## Which tool to use

| Need | Use |
|---|---|
| Sync / health / drift diagnostics | read-only `argo` MCP + ops `ops_gitops_status` |
| Normal change (code, chart, values, env, image) | edit manifest in service repo → commit → push → `bin/deploy --wait` |
| Stuck sync, stale operation, failed PreSync hook Job | `bin/prod-sync --dry-run --force` then `bin/prod-sync --force` |
| One-time bootstrap, or a rare `Application.spec` change with no git path | opt-in `argo-writer` MCP / Executor app, approval-gated |

`argo-writer` is **never** the default path for routine deploys.

## Read-only diagnostics (always available)

- `argo` MCP: `argocd-mcp@latest` with `MCP_READ_ONLY=true`; token file ref
  `~/.config/secrets/ARGOCD_API_TOKEN`. List Applications, get app details,
  history and rendered manifests.
- ops MCP `ops_gitops_status` (read-only): Applications whose sync is not
  `Synced` or health not `Healthy`, with counts `applications`, `drifted`,
  `out_of_sync`, `unhealthy`. Optional `namespace` (default `argocd`).
- Use these first. Never enable a writer just to look at status.

## GitOps-first changes

1. Edit the service's GitOps manifest / chart values in a worktree on dev-mf
   (never on prod); commit and push to the canonical branch (`master`).
2. For a release, run `bin/deploy --wait` from the service repo: publishes,
   bumps the Application revision, pushes, then waits for `Synced + Healthy`.
   `--wait` is read-only — it never syncs or repairs.
3. Verify with read-only `argo` / `ops_gitops_status`.
4. For a stuck sync, stale operation or failed PreSync migration Job, from the
   service repo:
   ```sh
   bin/prod-sync                   # status only; changes nothing
   bin/prod-sync --dry-run --force # print the exact plan; execute nothing
   bin/prod-sync --force           # apply full manifest, repair, sync, wait
   ```
   `bin/prod-sync` requires `--force`, applies the **full** manifest (never a
   one-field patch), and only deletes a *failed* migrate hook Job under a
   strict, name- and annotation-matched contract.

## The opt-in writer (rare)

`argo-writer` is a separate MCP profile (`argocd-mcp@0.9.0`, no read-only flag)
plus a separate Executor app. Use it only for:

- one-time bootstrap of an Application that has no GitOps path yet;
- a rare `Application.spec` change that cannot be made by commit + push.

Hard rules:

- Never use the writer to delete Applications/projects/resources or to manage
  clusters or repositories. Never use it for routine deploys — use
  `git revert` + Argo sync.
- Never pass, echo, log or commit token values or other secrets. File refs only.
- No prod SSH. Prefer `bin/prod-sync` for repair.

### Enable for a session

Run from the mainframe config repo on **each** machine (Mac and dev-mf):

```sh
cd ~/code/kaka-ruto/mainframe        # or your worktree
mf mcp enable argo-writer            # mcp/registry.json: enabled = true
# edit fleet/dev.yml: remove argo-writer from mcp.disabled for macbook AND dev-mf
agents/opencode/bin/sync-mcp         # regenerate ~/.config/opencode/opencode.json
mf mcp enabled                       # argo-writer should be listed
agents/opencode/bin/sync-mcp --check # no pending diff
```

The Executor writer app is deliberately **not** in `apps.json`; deploy it
explicitly where needed with `mcp/servers/executor/deploy-writer-app.sh`. Its
`index-writer.ts.tpl` wraps **every** tool (including reads) in
`withApprovals(..., always())` — every call prompts a human for approval. Do
not bypass the prompt or edit the template to remove it.

### Token file and rotation

- Read-only: `~/.config/secrets/ARGOCD_API_TOKEN` (mode 0600).
- Writer: separate `~/.config/secrets/ARGOCD_WRITER_API_TOKEN` (mode 0600),
  scoped to the Argo CD `default` project. Never reuse the read-only token.
- `bin/secrets-materialize` writes both as 0600 from Infisical and never
  prints values.
- Tokens expire: on 401 / auth errors, rotate the token in Argo CD, update the
  secret in Infisical, re-run `bin/secrets-materialize`, then re-run
  `agents/opencode/bin/sync-mcp`. If a value ever lands in git, rotate it —
  deleting it from history does not revoke it.

### Verify and revert a writer change

- Verify with read-only `argo` / `ops_gitops_status`: `Synced` + `Healthy`,
  expected revision, no drift.
- Revert spec changes in git (`git revert <commit>` + push) wherever a GitOps
  path exists. Do not use the writer to delete or roll back resources.
- After the session: `mf mcp disable argo-writer`, restore `argo-writer` to
  both `mcp.disabled` lists in `fleet/dev.yml`, and re-run
  `agents/opencode/bin/sync-mcp` on both machines.
