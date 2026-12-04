---
name: anywaye-gates
description: Run quality gates and fix failing tests in anywaye checkouts on the Mac or dev-mf (boax, identity, website, billing, harness) — exact gate commands, the local prerequisites behind most "pre-existing" failures (Postgres roles, golangci-lint, port conflicts), and the user's rules for test fixes (tests first, no skips, no weakening, report environment-only blockers, do not commit). Use when asked to "fix failing tests", run bin/prime / make verify / bun run check, or when identity or billing tests fail with permission or role errors.
---

# Gates and test fixes in anywaye repos

Checkout root:
- Mac: `$HOME/code/anywaye/<repo>` (normally `/Users/kaka/code/anywaye/<repo>`).
- dev-mf: `/code/anywaye/<repo>`.

Resolve it once with `REPO_ROOT=$(test -d /code/anywaye/<repo> && echo /code/anywaye/<repo> || echo $HOME/code/anywaye/<repo>)`. Never assume the Mac path on the box or vice versa. The `dev-mf` skill covers VPS-specific operations.

## Gate commands

| repo | full gate | notes |
|---|---|---|
| boax | `make verify` | fmt-check, vet, race tests, sdk-test, helm-lint |
| boax (Postgres store) | `make test-postgres PG_PORT=<free port>` | starts `postgres:17-alpine` in Docker; default port 55432 is often busy |
| identity | `bin/prime` (or `bin/prime --fast`) | reads `TEST_DATABASE_URL` |
| harness | `bun run check` | lint + typecheck; leave harness alone unless a fix genuinely needs it |
| website | `npm test`, `./bin/lint`, `npm run typecheck`, `bin/prime` | vitest |
| billing | `bin/ci`, Rails tests | |

Run the narrowest check first: `go test ./internal/<pkg>/…`, `npm test -- <file>`, `bin/rails test <file>`.

## Environment prerequisites (the usual cause of "pre-existing" failures)

- **Database roles.** identity and billing need a real Postgres with kit-style roles: `identity` (owner, needs `CREATEDB` for identity's migration tests) + `identity_app`, and `billing` + `billing_app`. The app role is what makes RLS fire. identity: `TEST_DATABASE_URL=postgres://identity:<pw>@127.0.0.1:<port>/postgres bin/prime` (`bin/provision-testdb` derives the roles). A superuser scratch database produces `permission denied for table users`, missing-role errors and timeouts — report these, keep RLS strict. On dev-mf the shared Postgres is on `localhost:15500` (user/password `anywaye`); on the Mac use the local kit setup.
- **golangci-lint** must be on PATH for identity; install the pinned version with `mise`. A test fails by design when it is absent.
- **Port 3000 on the Mac** is taken by Infisical, so identity's compose boot test needs a free `PORT`. Check the actual listener on dev-mf instead of assuming.
- **commentlint** (`commentlint.py`) exists at `/data/workspace/platform/scripts/` on dev-mf; on the Mac those website/billing `bin/prime` comment checks cannot run. `cafe` is needed for website `tests/validate-ci.sh`.

## Rules for fixing tests (the user's)

- Verify every reported failure yourself before changing anything.
- Write or adjust the test so it can fail, then make it pass.
- No `t.Skip` / `test.skip`, no weakened assertions, no fake passes.
- Environment-only blocker: state the exact prerequisite and leave the test honest.
- Do not invent prices, do not add dependencies.
- Do NOT commit or push unless asked; another agent may own the tree. Work in the working tree only when the task says so, otherwise in a worktree (skill `anywaye-worktrees`).
- Do not touch `anywaye/harness` unless a fix genuinely requires it.
- Report per repo: files changed, tests run, anything deliberately left failing and the exact reason.