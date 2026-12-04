# Mainframe Project

Personal dev environment config. Provisioned with mf.

See https://github.com/anywaye/mainframe for docs.

## Structure

```
mainframe/
├── mainframe.yml          # Machine config (mode, secrets, references)
├── packages.conf          # System packages (brew/apt/dnf)
├── runtimes.conf          # Language versions (mise format)
├── mcp/                   # MCP servers (registry + configs)
├── skills/                # AI agent skills
├── shell/                 # Shell config (zsh, bash)
├── git/                   # Git config (gitconfig, gitignore)
├── editor/                # Editor config (nvim/astronvim)
├── terminal/              # Terminal config (tmux, kitty, alacritty)
├── opencode/              # OpenCode provider/MCP blocks (file refs, no secrets)
├── secret-refs/           # Machine secret names only (never values)
├── docs/                  # Design specs
├── ssh/                   # SSH config (no keys)
├── bin/                   # Custom scripts
├── os/                    # OS-specific settings
├── .env.template          # Environment variables
├── sandbox.yml            # Sandbox spec
├── Dockerfile             # Container image
└── sync.sh                # Sync script
```

## Setup

```bash
# Install mf
curl -fsSL https://get.mainframe.sh | bash

# Clone this config
mf init https://github.com/kaka-ruto/mainframe.git

# Apply to machine
mf apply
```

## Secrets and OpenCode

Human-visible secrets (web logins) live in Bitwarden. Machine-read secrets live
in Infisical, with `mf secrets` as the local-first store. No secret value is
committed: `secret-refs/machine.conf` lists names only.

```sh
bin/secrets-materialize     # write Infisical secrets to ~/.config/secrets (0600)
bin/opencode-sync-providers # apply opencode/provider.json with {file:...} refs
bin/mcp-sync-opencode       # apply mcp/config.json + opencode/mcp-infisical.json
```

OpenCode resolves `{file:...}` at load time and reloads config live, so no
restart is needed. See `docs/superpowers/specs/2026-12-04-secret-backed-configs-design.md`.

To enable the pre-commit secret guard on each machine:

```sh
git config core.hooksPath hooks
```

It rejects staged JWTs, Infisical tokens, provider keys and private-key headers.
No secret value is committed; if one ever is, rotate it — removing it from
history does not revoke it.

## Publishing box specs to boax

This repo is the single source of truth for what an agent box contains.
`sandbox.yml` + `sync.sh` are consumed two ways:

- **mf apply (host)** — configures your own interactive agent environment.
- **boax (boxes)** — `boax/config.json` is the published projection of
  `sandbox.yml` as boax `templates` + `profiles` + `pools`. Merge it into the
  boax-server config; `boax sync --repo <this repo>` (or
  `BOAX_CONFIG_REPO=<this repo>`) pulls `sync.sh` into a box.

Boxes are long-lived: runs reuse pool boxes and refresh them via snapshots —
they are not destroyed per run. Rule of thumb: **the box spec lives here, never
in boax or any.** See the "Role boundaries" section in the mf/boax/any READMEs.
