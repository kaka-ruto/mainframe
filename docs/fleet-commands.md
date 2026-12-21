# Fleet dependency commands (`bin/fleet-run`)

`bin/fleet-run` runs **one named, pre-approved dependency command** on every
machine in the dev fleet. It starts with `opencode.upgrade`, but the design is
generic: any dependency's own command can be added as a reviewed manifest
change. It never executes an upgrade on its own — the real run needs your
explicit go-ahead.

## Why `mf` has no fleet exec

`mf` is a declarative provisioner: it applies the config in this repo
(`mf apply`, `mf apply bin`, `mf apply services`, …). It deliberately has no
"run this command on all machines" operation. An arbitrary fleet exec would be
a remote-code path with three problems:

- **No allowlist** — a caller could pass any shell string to every machine,
  turning a config tool into a blind remote shell.
- **No review boundary** — commands would not live in git, so there is no
  review, no diff and no record of what the fleet was told to do.
- **No safety story** — parallel execution, secret leakage and silent failures
  are easy and hard to audit.

`fleet-run` fills the narrow gap without changing `mf` or its upstream repo.
It adds an **allowlist** (`fleet/commands.yml`), a **dry-run default**, an
**explicit confirmation gate**, **sequential** execution with **abort on first
failure**, and an **audit trail**. The script lives in `bin/` and is synced to
each machine by `mf apply bin` (`mainframe.yml` → `dev.bin: bin/`).

## Adding a dependency command

Commands are declared in `fleet/commands.yml`. Adding one is a **reviewed git
change** — the CLI never accepts a command string from the caller. A caller may
only name an allowlisted command and (optionally) pass a validated `target`.

```yaml
version: 1
commands:
  <name>:                         # e.g. opencode.upgrade
    description: "..."            # shown by `bin/fleet-run list`
    variants:                     # one per OS / machine group
      - match:
          os: macos               # exact os, family (linux), or wildcard (ubuntu-*)
        command: [exe, arg, arg]  # fixed argument vector, no shell
      - match:
          os: [ubuntu-24.04, "ubuntu-*", linux]
        command: [exe, arg]
    target:                       # optional; omit to disallow targets entirely
      enabled: true
      pattern: '^[A-Za-z0-9][A-Za-z0-9._@+-]{0,63}$'
    checks:                       # optional; read-only version reporting
      before: [exe, --version]
      after:  [exe, --version]
    safety:
      mutates_local_install: true
      requires_explicit_apply: true
      parallel: false
      rollback: none
      notes: "..."
```

Rules enforced in code, not just by convention:

- `command` and `checks.*` are **argument vectors**, never shell strings. The
  first element is the executable. They run without a shell locally; over ssh
  each element is shell-quoted.
- `target` is appended as **one** argument and must fully match `pattern`.
  Spaces, extra flags and shell metacharacters are rejected before any run.
  **No version is hardcoded in the manifest** — a version is supplied by the
  caller as a validated target (e.g. `--target 2.5.1`).
- Machine selection comes from `fleet/dev.yml` (`machines[].name/host/os`),
  never from a hardcoded list. `host: local` runs directly; any other host is
  an ssh alias reached with `-o BatchMode=yes`.
- If more than one variant matches an OS with the same specificity but
  different commands, the runner refuses to guess. Put the most specific
  variant first; exact matches win over families/wildcards.
- **No secret values** belong in the manifest, the audit log or chat output.

The os match is exact for `macos`/`darwin` and specific versions, treats
`linux` as the Linux family, and supports a trailing `*` wildcard prefix.

## Safety model

1. **Dry run by default.** Both `plan` and `run` print the exact machines,
   transport, resolved command and before/after checks, then do nothing.
2. **Explicit confirmation gate.** `run … --apply` is refused unless
   `--confirm` carries the exact phrase `APPLY <command> [<target>]`. A wrong
   or missing phrase exits non-zero before anything executes.
3. **Sequential, abort on first failure.** Machines run one at a time in
   manifest order. A non-zero command exit stops the fleet; remaining machines
   are recorded as `skipped`. A failing check is reported but does not abort
   (checks are informational, read-only version probes).
4. **Version reporting.** When `checks.before` / `checks.after` exist, their
   first output line is printed around each command so you can see the before
   and after versions.
5. **Audit trail.** A successful `--apply` appends one JSON line to
   `~/.local/state/fleet-run/audit.jsonl` (directory `0700`, file `0600`). It
   holds only timestamps, actor, command name, target, statuses, exit codes and
   short version strings — never raw command output or secret values.
6. **No rollback claims.** `opencode upgrade` mutates the local installation on
   each machine. There is no automatic rollback: to return to a known version,
   pass that version as the target on every machine.
7. **No parallelism.** Execution is strictly sequential. There is deliberately
   no parallel flag; adding one would be a separate, explicitly reviewed change.

## Usage

```sh
# 1. See what is allowlisted.
bin/fleet-run list

# 2. Dry run: show both machines and the resolved per-OS commands.
bin/fleet-run plan opencode.upgrade

# 3. Optional: pin a validated version (never hardcoded in the manifest).
bin/fleet-run plan opencode.upgrade --target 2.5.1

# 4. Real run (mutates both machines) — requires the exact confirmation phrase.
bin/fleet-run run opencode.upgrade --apply --confirm "APPLY opencode.upgrade"

# 4b. Real run pinned to a version:
bin/fleet-run run opencode.upgrade --target 2.5.1 \
  --apply --confirm "APPLY opencode.upgrade 2.5.1"
```

`run` without `--apply` is identical to `plan`. Use `--fleet-file <path>` to
point at an alternate fleet file (default `fleet/dev.yml`). Use
`FLEET_COMMANDS_REPO` to point at the checkout when running a synced copy from
outside the repo.

## `opencode.upgrade` specifics

| machine | os | transport | resolved command | why |
| --- | --- | --- | --- | --- |
| `macbook` | `macos` | local | `opencode upgrade --method npm` | `@opencode/cli` is a global npm package under mise node 22 |
| `dev-mf` | `ubuntu-24.04` | `ssh dev-mf` (BatchMode) | `opencode upgrade` | installed via the curl installer into `~/.opencode/bin` |

Both variants are followed by the read-only check `opencode --version` before
and after the command. At the time of writing both machines report `v2.5.1`;
that version is **not** hardcoded in the manifest — it is only what the check
reported. `opencode upgrade` rewrites the local installation, so **the real run
requires your explicit go-ahead** via `--apply` plus the confirmation phrase.
