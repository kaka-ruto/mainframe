# Secret-backed configs in mainframe

Date: 2026-12-04

## Goal

Make this repo the single versioned place for machine config, so moving to
another machine reproduces the setup quickly. No secret value may be committed.
Human-visible secrets belong in Bitwarden; machine-read secrets belong in
Infisical, with `mf secrets` as the local-first store.

## Decisions

- OpenCode reads secrets through V2 `{file:~/.config/secrets/NAME}` references.
  OpenCode watches config and reloads live, so no service restart is needed and
  running sessions are not interrupted.
- The live `~/.config/opencode/opencode.json` stays a regular file. Existing
  `bin/opencode-sync-providers` and `bin/mcp-sync-opencode` replace it with
  `os.replace`, which would break a symlink; the repo versions the provider and
  MCP blocks those scripts own.
- Bitwarden is locked and is left untouched in this change. Web logins remain
  there; no human-visible secret needs to move.

## Layout

- `opencode/provider.json` — V2 `providers` block with `{file:...}` API keys.
- `opencode/mcp-infisical.json` — OpenCode-shaped Infisical server with
  `{file:...}` token reference.
- `secret-refs/machine.conf` — secret names only (never values).
- `bin/secrets-materialize` — writes each named secret from Infisical to
  `~/.config/secrets/NAME`, mode 0600, with `mf secrets get` as offline fallback.
- `bin/opencode-sync-providers`, `bin/mcp-sync-opencode` — updated to apply the
  redacted blocks and to preserve unrelated local settings.

## Data flow

1. Store each secret once with `mf secrets set`, then `mf secrets push-infisical`.
2. On each machine, `bin/secrets-materialize` reads the manifest and writes the
   0600 files.
3. The sync scripts write `{file:...}` references into the live OpenCode config.
4. OpenCode resolves the references at load time; values never enter the repo.

## Safety and verification

- Verify by presence, length and hash only; never print a secret value.
- Back up the old config at mode 0600 before applying; restore it if validation
  fails.
- Verify with JSON parsing, both sync scripts' `--check`, Infisical listing of
  names, 0600 file modes, and OpenCode service health.
- Git history still contains the previously committed raw provider keys. Those
  credentials should be rotated at the provider; rotation is out of scope here
  because it needs provider access.
