
# Portable Git & GitHub Setup - Design Spec

Date: 2026-12-13
Status: Approved for implementation planning
Scope: kaka-ruto/mainframe (dotfiles) and anywaye/mainframe (the mf CLI)

## 1. Problem

~/.gitconfig is a symlink into the shared dotfiles checkout (~/code/kaka-ruto/mainframe/git/gitconfig) on both the macOS laptop and the Linux dev box dev-mf. That shared file contains:

~~~ini
[credential "https://github.com"]
	helper =
	helper = !/opt/homebrew/bin/gh auth git-credential
~~~

/opt/homebrew/bin/gh exists only on macOS. On dev-mf, gh lives at /usr/bin/gh, so every HTTPS GitHub credential lookup fails with "/opt/homebrew/bin/gh: not found" followed by "could not read Username". Both machines are authenticated to GitHub with gh, so only the path is wrong.

Root cause at the system level: applyAuth in anywaye/mainframe/internal/cmd/auth.go runs exec.Command("gh", "auth", "setup-git").Run() after "gh auth login". gh auth setup-git hardcodes the local absolute gh path into the global config. Because that config is a symlink to the shared dotfiles file, whichever machine runs mf apply last re-breaks the other. A config-only fix decays on the next apply.

Verified facts:
- Both machines have identical shared config (md5 0c251143f01493b0802e8184d56c0277).
- Both machines have gh v2.103.3 on PATH and logged in as kaka-ruto.
- macOS token scopes: gist, read:org, repo - no admin:public_key.
- Linux token scopes include admin:public_key.
- SSH git works on both ("ssh -T git@github.com" succeeds); no url.*.insteadOf rewrites exist.
- 13 HTTPS remotes on dev-mf embed 40/55-character tokens in their URLs.
- dev-mf dotfiles checkout has two unrelated modified files (shell/zsh/zshrc, ssh/config) - do not touch them.

## 2. Goals / Non-goals

Goals:
1. No absolute executable paths in the shared git config; gh resolved at runtime.
2. mf apply must never reintroduce an absolute path.
3. A machine-local escape hatch for genuine per-machine differences.
4. mf doctor detects this class of regression.
5. One command, "mf git setup", for full per-machine Git/GitHub onboarding: SSH key generation, SSH config, known_hosts, public-key upload to GitHub, and HTTPS helper verification.

Non-goals:
- Changing SSH transport for existing repos (SSH git is unaffected by credential helpers and already works).
- Rewriting HTTPS remotes to SSH via url.*.insteadOf.
- Migrating the 13 token-bearing HTTPS remotes (tracked as a follow-up).
- Removing osxkeychain from the shared config (see section 4 for why a local general helper is unsafe).
- A "mf git credential" runtime credential helper command (rejected: too much surface for a tiny security-sensitive interface).

## 3. Architecture / ownership

| Owner | Responsibility |
|---|---|
| kaka-ruto/mainframe/git/gitconfig | Portable shared git config; no machine-specific paths |
| ~/.gitconfig.local | Optional machine-local overrides, URL-scoped, included last |
| anywaye/mainframe/internal/cmd/auth.go | Machine-local auth setup during mf apply; no absolute helper writes |
| anywaye/mainframe/internal/cmd/doctor.go | Regression checks for HTTPS helper and SSH setup |
| New anywaye/mainframe/internal/cmd/git.go | mf git setup command group |

## 4. Shared config change

Final lines at the end of git/gitconfig:

~~~ini
# Written by Corey Haines, Bore Collins
# Scriptified by Gary Bernhardt
# PORTABILITY: never run gh auth setup-git here or from mf apply - it hardcodes
# the local gh path into this shared dotfiles file and breaks the other machine.
# gh is resolved via PATH at runtime; per-machine overrides go in ~/.gitconfig.local.
[credential "https://github.com"]
	helper =
	helper = !gh auth git-credential
[credential "https://gist.github.com"]
	helper =
	helper = !gh auth git-credential

# Keep last. A local override must be URL-scoped and begin with "helper ="
# to clear the shared helper above.
[include]
	path = ~/.gitconfig.local
~~~

The empty "helper =" lines are load-bearing: they reset the global osxkeychain helper for those URLs before gh is added. Do not delete them.

Verified include semantics (both platforms, sentinel helpers): a general helper defined in the included local file runs AFTER URL-scoped helpers and overrides them for github.com. Therefore:
- Keep "[credential] helper = osxkeychain" in the shared config - the scoped resets already neutralize it for GitHub, and all HTTPS remotes today are github.com.
- Any local override must use "[credential "https://github.com"]" with a leading "helper =", not a general "[credential]" helper.
- A missing ~/.gitconfig.local is silently ignored (verified).

## 5. mf apply auth step changes

In applyAuth (internal/cmd/auth.go):
1. Remove exec.Command("gh", "auth", "setup-git").Run() entirely. Keep "gh auth login --with-token" (and interactive fallback) as the auth mechanism.
2. Print that the portable helper comes from the shared dotfiles config.
3. Add a secret-safe verification: run "git credential fill" with stdin "protocol=https
host=github.com

" and GIT_TERMINAL_PROMPT=0; discard stdout; report OK/FAIL only. Never log tokens.
4. SSH key from auth.ssh_key_secret becomes a fallback only: skip writing ~/.ssh/id_ed25519 from the secret when a per-machine ~/.ssh/id_ed25519_* key already exists. That unsuffixed key at ~/.ssh/id_ed25519 is legacy fallback state, not a completed setup. mf git setup is the preferred key-creation path.
5. Keep known_hosts seeding and the "ssh -T git@github.com" check unchanged.

## 6. New mf git setup command

New file internal/cmd/git.go, registered in root.go as a "git" command group with a "setup" subcommand.

Flags: --token (or GITHUB_TOKEN env), --dry-run, --host (hostname label for key/title, default from os.Hostname()), --github-user (default from mainframe.yml auth.github_user or "gh api user").

Flow (idempotent; safe to re-run):

1. Preflight - require gh on PATH and network access. Resolve upload token in order: --token / GITHUB_TOKEN, then auth.github_token_secret via "mf secrets get" (if config repo is present), then "gh auth token". If the secret is absent or "mf secrets get" fails, fall through silently to the next source. Verify admin:public_key scope (for example "gh ssh-key list" with the resolved token as GH_TOKEN). If absent, fail with: "This API operation needs the admin:public_key scope. Run: gh auth refresh -h github.com -s admin:public_key". macOS currently needs this; Linux does not.
2. Key - the per-machine key path is ~/.ssh/id_ed25519_<sanitized-host>, where <sanitized-host> is os.Hostname() lowercased with characters outside [a-z0-9-] replaced by "-" (for example Kakas-MacBook-Pro.local becomes kakas-macbook-pro-local). If that key does not exist, generate with "ssh-keygen -t ed25519 -f <path> -C <user>@<host> -N ''", mode 0600. Derive the public key with "ssh-keygen -y -f <path> > <path>.pub". If it exists, reuse it.
3. SSH config - idempotently manage a "Host github.com" block in ~/.ssh/config delimited by the exact marker lines "# >>> mainframe git github.com >>>" and "# <<< mainframe git github.com <<<". Replace only the content between markers; create the block if absent; leave all other lines untouched. The block contains IdentityFile <path> (the same path from step 2), IdentitiesOnly yes, and User git. Preserve file mode 0600.
4. known_hosts - for github.com: "ssh-keygen -F github.com" guard, then "ssh-keyscan -H github.com >> ~/.ssh/known_hosts".
5. Upload - list existing keys ("gh ssh-key list") and compare fingerprints; only if absent, run "gh ssh-key add <path>.pub --title <host> (<os>)" with the resolved token. This makes re-runs no-ops. This is an external state change: --dry-run must print the intended command without executing it.
6. Verify - "ssh -T -o BatchMode=yes git@github.com" must contain "Hi <github-user>!"; then masked "git credential fill" for HTTPS must succeed. Print a short summary including the public key fingerprint and the portable helper value.
7. Never call gh auth setup-git and never write an absolute path into git config.

Key strategy decision: per-machine keys (approved). The shared SSH_KEY_GITHUB secret remains only as a fallback in applyAuth; mf git setup does not read it for key creation.

## 7. mf doctor checks

Add alongside existing checks:
- credential.*.helper values must not contain absolute executable paths (the exact regression). Fix hint: use "!gh auth git-credential"; never run gh auth setup-git.
- gh resolves on PATH and "gh auth status" succeeds.
- A per-machine SSH key exists at ~/.ssh/id_ed25519_* with mode 0600. A legacy ~/.ssh/id_ed25519 fallback does not satisfy this check; report "per-machine SSH key missing (run mf git setup)" instead.
- github.com present in ~/.ssh/known_hosts.
- "ssh -T git@github.com" succeeds as the configured GitHub user.
- Public key registered on GitHub (scope permitting; skip with a note if admin:public_key is unavailable).

"mf doctor --fix" may repair the shared helper to "!gh auth git-credential" only. It must never write an absolute path. "mf check" already calls doctor, so it inherits these checks.

## 8. Error handling

| Condition | Behavior |
|---|---|
| gh missing | Clear error; install gh or use a URL-scoped entry in ~/.gitconfig.local |
| No admin:public_key scope | Fail before any key generation/upload with the exact refresh command |
| Key generation fails | Abort before upload; no partial GitHub state |
| Upload already exists | No-op, reported as already registered |
| ssh -T fails after upload | Report key fingerprint and known_hosts state for debugging |
| HTTPS credential fill fails | Report resolved helper value; do not print credentials |
| --dry-run | Print every intended action, execute nothing |

## 9. Testing / verification

Already executed during design (record here, do not repeat with real tokens):
- Sentinel helper config tests on both platforms confirmed: URL-scoped local reset clears the shared helper; general helpers remain intact for other hosts.
- "gh auth status" and "ssh -T git@github.com" verified on both machines.

Implementation tests:
- Unit tests for token resolution order, scope error message, SSH-config block idempotency, and helper-path detection in doctor.
- "mf git setup --dry-run" on both machines; compare output.
- After implementation on both: "git config --get-urlmatch credential.helper https://github.com/foo/bar" returns "!gh auth git-credential"; mf doctor green; masked "git credential fill" succeeds; ssh -T succeeds; "gh ssh-key list" shows one key per machine.
- Real key upload requires explicit user approval before running.

## 10. Rollout / hygiene

- Implement anywaye/mainframe changes in a worktree on dev-mf; never edit canonical master there.
- Edit only git/gitconfig in the dotfiles repo; leave dev-mf's shell/zsh/zshrc and ssh/config modifications untouched.
- Commit the spec doc in the dotfiles repo only; do not push without asking.
- Order: shared config first (fixes Linux immediately), then mf changes, then mf git setup on one machine with approval, then the other.
- The implementation plan is phased: Phase 1 is the portable helper, mf apply fix and doctor guard; Phase 2 is mf git setup. Each phase gets its own verification gate.

## 11. Risks / mitigations

| Risk | Mitigation |
|---|---|
| mf apply reintroduces absolute path | Remove setup-git call + doctor guard |
| Mac token lacks key-upload scope | Preflight with actionable refresh command; or resolved secret token |
| Shared key overwritten by new per-machine keys | applyAuth treats secret key as fallback only when no machine key exists |
| Local general helper breaks GitHub scoping | Document URL-scoped requirement; doctor checks helper values |
| External GitHub state change | Idempotent fingerprint check, --dry-run, explicit approval for real run |
| Bootstrap ordering (mf init before git auth) | mf init clones over HTTPS with token; SSH setup follows with mf git setup |

## 12. Follow-ups (separate changes)

- Enable auth.github_token_secret and migrate the 13 token-bearing HTTPS remotes on dev-mf to the credential helper.
- Refresh the macOS gh token with admin:public_key once, so key management works there.
- Consider scoping osxkeychain to macOS only once a non-GitHub HTTPS host appears.

## 13. Decision log

- Rejected config-only fix: decays on next mf apply.
- Rejected "mf git credential" as runtime helper: too much surface/coupling for a tiny helper interface.
- Rejected script wrapper: both machines have gh on PATH; local include covers exceptions.
- Chosen per-machine SSH keys over shared secret key (approved by user).