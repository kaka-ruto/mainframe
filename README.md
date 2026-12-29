# Mainframe Project

Personal dev environment config. Provisioned with mf.

See https://github.com/anywaye/mainframe for docs.

## Structure

```
mainframe/
├── mainframe.yml          # Machine config (mode, secrets, references)
├── packages.conf          # System packages (brew/apt/dnf)
├── runtimes.conf          # Language versions (mise format)
├── mcp/                   # MCP servers (registry + configs, Executor bridges/apps)
├── skills/                # AI agent skills
├── services/              # Autostart service declarations (one YAML per service)
├── dns.yml                # Resolver settings applied at boot
├── apps/                  # Local Executor app sources├── shell/                 # Shell config (zsh, bash)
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
curl -fsSL https://raw.githubusercontent.com/anywaye/mainframe/master/install.sh | bash

# Clone this config
mf init https://github.com/kaka-ruto/mainframe.git

# Apply to machine
mf apply
```

## Git and GitHub auth

`git/gitconfig` is shared by every machine, so it must stay portable: the
credential helper is `!gh auth git-credential` (resolved via PATH at runtime),
never an absolute path. Never run `gh auth setup-git` — it hardcodes this
machine's `gh` path into the shared file and breaks the other machines. The
empty `helper =` lines are intentional resets; keep them.

Machine-specific overrides go in `~/.gitconfig.local`, included last. Use a
URL-scoped section with a leading `helper =` reset:

    [credential "https://github.com"]
        helper =
        helper = !/path/to/local/helper

On a new machine:

    mf git setup --dry-run   # show the plan
    mf git setup             # generate a per-machine SSH key, register it on GitHub, verify SSH + HTTPS

`mf doctor` checks for absolute helper paths, gh auth, the per-machine SSH
key, known_hosts and GitHub access. `mf doctor --fix` only repairs helper
values to the portable form.

Git hooks live in `git/templates/hooks/` (installed into new clones through
`init.templateDir`; each repo's `.git/hooks/{pre-commit,post-checkout,post-merge}`
dispatches to `git/hooks/*.<type>`). After pulling a template change, update
existing clones on each machine with `git/install-hooks.sh` — repos with their
own `core.hooksPath` are skipped.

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

## Services and DNS autostart

Machine autostart is declarative and fleet-scoped. `services/*.yml` declares
commands, scope, type, per-OS overrides and ordering; `fleet/dev.yml` picks
which services apply to each machine via `services.enabled` / `disabled`:

- `macbook` → `executor-bridges` (starts the local Executor stdio bridges at boot)
- `dev-mf` → `opencode`, `dev-stack`, `dns-persist`

`dns.yml` declares public resolvers for dev-mf's `eth0`. `mf apply dns` applies
them now and installs `mainframe-dns.service` so they survive a reboot;
`services/opencode.yml` and `services/dev-stack.yml` are ordered after it.

```sh
mf services list          # what applies to this machine
mf services status        # native unit state
mf apply services         # render, install and activate units
mf dns status             # current resolver settings
mf apply dns              # apply dns.yml and install the boot unit
```

## Executor apps (local, no cloud)

Executor is the MCP gateway for this machine. `mcp/servers/executor/` holds the
data-driven setup: `apps.json`, `bridges.json`, `verify.json` and the generic
scripts that bridge local stdio MCPs to HTTP (via `supergateway`) and import
them as Executor apps. Nothing is stored in Executor Cloud.

```sh
mcp/servers/executor/bootstrap.sh   # install, bridge, deploy apps, sync agents
mcp/servers/executor/verify-apps.sh # read-only smoke test of every app
```

`apps/browser-api/` is a local Executor app exposing the real-browser
primitives of https://github.com/anywaye/browser-api (tabs, eval, wait_for,
snapshot, input, screenshot, console, network) to agents through code mode.
`mcp/servers/agent-reach/` wraps Agent Reach's read-only CLI as MCP tools, with
`x_read` / `x_profile` / `x_search` falling back to your real Chrome session
through browser-api — no separate Reach browser and no login needed for reads.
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

### Fleet dependency commands

`mf` has no fleet exec by design. `bin/fleet-run` adds a narrow, allowlisted way
to run one named dependency command on every machine (starting with
`opencode.upgrade`). Commands come only from `fleet/commands.yml`; the CLI never
accepts an arbitrary shell string. Dry-run is the default and the real run
needs `--apply` plus an exact confirmation phrase. See
[docs/fleet-commands.md](docs/fleet-commands.md) for the safety model, how to
add a command, and exact usage.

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