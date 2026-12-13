
# Portable Git & GitHub Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Make shared git config portable across macOS/Linux and add a one-command per-machine GitHub SSH onboarding path in mf.

**Architecture:** The shared dotfiles gitconfig contains only PATH-resolved helpers plus a trailing local include. The mf CLI owns machine-local auth during apply, regression checks in doctor, and a new git setup command that generates a per-machine SSH key, configures SSH, registers the public key on GitHub, and verifies both SSH and HTTPS auth.

**Tech Stack:** Go 1.26, Cobra, git CLI, gh CLI, POSIX shell; repos kaka-ruto/mainframe (dotfiles) and anywaye/mainframe (mf CLI).

Spec: docs/superpowers/specs/2026-12-13-portable-git-auth-design.md

---

### Task 1: Portable shared gitconfig (Phase 1)

Files:
- Modify: kaka-ruto/mainframe/git/gitconfig (final credential sections and trailing include)
- Test: manual sentinel config verification on both platforms

- [ ] Step 1: Replace the two absolute helper lines with "!gh auth git-credential", keep the empty reset lines, add the portability comment and the trailing [include] path = ~/.gitconfig.local.
- [ ] Step 2: Verify with a temporary GIT_CONFIG_GLOBAL sentinel config on macOS and dev-mf that only the URL-scoped helper runs for github.com and that a missing include is silently ignored.
- [ ] Step 3: Run "git config --get-urlmatch credential.helper https://github.com/kaka-ruto/mainframe.git" on both machines; expect "!gh auth git-credential".
- [ ] Step 4: Commit the dotfiles change. Do not push without asking; if pushing is approved, pull on dev-mf without touching its unrelated modified files.

### Task 2: mf apply auth fix (Phase 1)

Files:
- Modify: anywaye/mainframe/internal/cmd/auth.go
- Test: anywaye/mainframe/internal/cmd/auth_test.go (new)

- [ ] Step 1: Write tests for: helper value portability detection, fallback-key guard when a per-machine key exists, masked credential verification. Run them to confirm failure.
- [ ] Step 2: Remove exec.Command("gh", "auth", "setup-git").Run(); keep gh auth login. Print that the helper comes from shared dotfiles.
- [ ] Step 3: Add secret-safe verification: run git credential fill with GIT_TERMINAL_PROMPT=0 and discard stdout; report OK/FAIL only.
- [ ] Step 4: Skip writing ~/.ssh/id_ed25519 from the secret when any ~/.ssh/id_ed25519_* key exists.
- [ ] Step 5: Run go test ./internal/cmd/... and confirm green. Commit in a worktree on dev-mf.

### Task 3: Doctor regression guard (Phase 1)

Files:
- Modify: anywaye/mainframe/internal/cmd/doctor.go
- Test: anywaye/mainframe/internal/cmd/doctor_test.go (new)

- [ ] Step 1: Write tests for absolute helper path detection and the exact fix hint; confirm failure.
- [ ] Step 2: Add checks: no absolute path in credential.*.helper, gh resolves and auth status succeeds, per-machine key with mode 0600, github.com in known_hosts, ssh -T works, public key registered when scope allows.
- [ ] Step 3: Ensure doctor --fix rewrites only to "!gh auth git-credential" and never writes an absolute path.
- [ ] Step 4: Run go test ./internal/cmd/... and commit.

### Task 4: mf git setup command (Phase 2)

Files:
- Create: anywaye/mainframe/internal/cmd/git.go
- Create: anywaye/mainframe/internal/cmd/git_test.go
- Modify: anywaye/mainframe/internal/cmd/root.go (register command group)

- [ ] Step 1: Write tests for token resolution order, graceful fall-through when the secret is absent, scope error message, sanitized host filename, and SSH config block idempotency with exact markers. Confirm failure.
- [ ] Step 2: Implement the git command group with setup subcommand and flags --token, --dry-run, --host, --github-user.
- [ ] Step 3: Implement preflight: gh on PATH, token resolution, admin:public_key check with actionable refresh message.
- [ ] Step 4: Implement key generation/reuse with mode 0600 and public key derivation; sanitize hostname per spec.
- [ ] Step 5: Implement marked SSH config block editing and known_hosts seeding.
- [ ] Step 6: Implement idempotent public key upload via gh ssh-key list/add; --dry-run executes nothing.
- [ ] Step 7: Implement verification: ssh -T and masked git credential fill; print summary with fingerprint.
- [ ] Step 8: Register in root.go, run go test ./internal/cmd/... and commit.

### Task 5: Verification and handoff (Phase 2)

- [ ] Step 1: On both machines run "mf git setup --dry-run" and compare outputs.
- [ ] Step 2: On both machines run mf doctor and confirm green (or expected scope note on macOS).
- [ ] Step 3: Verify HTTPS helper resolution and masked git credential fill on both.
- [ ] Step 4: Obtain explicit approval before any real key upload; then run mf git setup on one machine and verify "gh ssh-key list".
- [ ] Step 5: Update dotfiles README with the new command and the "never run gh auth setup-git" rule; commit.
