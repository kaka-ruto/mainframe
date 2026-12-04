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
├── agents/                # Per-agent config, scripts, chat sync (one dir per agent)
├── secret-refs/           # Machine secret names only (never values)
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
bin/secrets-materialize              # write Infisical secrets to ~/.config/secrets (0600)
agents/opencode/bin/sync-providers   # apply agent provider.json with {file:...} refs
agents/opencode/bin/sync-mcp         # apply mcp/config.json + agent mcp-infisical.json
```

OpenCode resolves `{file:...}` at load time and reloads config live, so no
restart is needed.

The pre-commit secret guard is enabled by default in this repo through
`git/hooks.gitconfig`, included from `git/gitconfig` via `includeIf`. It is scoped
to this repo so other repos keep their own hooks. It rejects staged JWTs,
Infisical tokens, provider keys and private-key headers.
No secret value is committed; if one ever is, rotate it — removing it from
history does not revoke it.

## Fleet setup

`mainframe.yml` declares `code_root: ~/code` for every fleet machine, `auth:`
(GitHub user, git identity, SSH key secret, known_hosts), `refs:` (third-party
repos shallow-cloned to `<code_root>/refs/{owner}/{repo}` from their upstream
URLs, never pushed here) and `worktrees:` (repos/branches recreated from git).
`dev.worktrees_dir` defaults to `<code_root>/worktrees`; new worktrees go to
`<worktrees_dir>/{repo}/{name}`.

`mf apply` installs the agents enabled in `agents/registry.json`, materializes
their secrets, verifies them, refreshes the shallow refs and the configured
worktrees. All of this is driven by git-synced config — no per-machine scripts.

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
