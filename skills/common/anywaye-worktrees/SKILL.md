---
name: anywaye-worktrees
description: Start, finish and push feature work in an anywaye repo the way the user expects — an isolated git worktree (other agents share the checkouts), the right base branch and remote names per repo, gate before merge, merge to master locally, remove the worktree, push to GitHub. Use for anywaye repos under $HOME/code/anywaye (Mac) or /code/anywaye (dev-mf) — boax, identity, any, website, billing, harness — or when the user says "use worktrees", "merge it", "clean the worktrees", "push to github".
---

# Anywaye worktree workflow

The user runs several agents at once against the same checkouts. Never do feature work in a main checkout, and never touch uncommitted changes there that you did not make.

Checkout root (`CHECKOUT`):
- Mac: `$HOME/code/anywaye/<repo>`.
- dev-mf: `/code/anywaye/<repo>`.

## 1. Start

```sh
CHECKOUT=$(test -d /code/anywaye/<repo> && echo /code/anywaye/<repo> || echo $HOME/code/anywaye/<repo>)
cd "$CHECKOUT"
git fetch --all --prune
git worktree add .worktrees/<short-name> -b <short-name> <base>
```

- Worktree location: inside the repo at `.worktrees/<short-name>`. dev-mf also uses the shared `/code/anywaye/worktrees/<repo>-<name>` (and the Mac `any` repo has historically used `$HOME/code/anywaye/worktrees/<repo>-<name>`). Either is fine; stay inside `.worktrees/` unless told otherwise.
- Base branch: local `master` for boax and any (their GitHub/VPS `master` refs lag local work); `origin/master` for identity and the other GitHub-origin repos. When unsure, compare `git log --oneline master..origin/master` and `origin/master..master` and pick the one that contains the latest work.
- If `.worktrees/` shows up as untracked, add it to `.git/info/exclude` — never commit an ignore rule to the shared `master` just to hide it. (The personal config repo itself does ignore `.worktrees/`; that is a different, non-shared repo.)

## 2. Baseline before any change

Run the repo's gate on the clean base (commands in the `anywaye-gates` skill). If it is red for an environmental reason, fix the environment first: the user's rule is "fix the baseline first then proceed with targeted verification".

## 3. Build

- Plan the tasks; for anything multi-repo or security-relevant, have a reviewer subagent check the plan before coding.
- Implement task by task: narrowest tests first, full gate before each commit, one commit per task.
- Go end to end, including a live check where one is possible ("go all the way until everything works").
- Keep implementation names (frpc, OpenSandbox, ports, keys) out of user-facing product output; operator config keys are fine.

## 4. Finish

1. Full gate green in the worktree; working tree clean.
2. Ask once: merge locally / push and open a PR / keep / discard. He usually picks merge locally and clean up.
3. Merge and verify from the main checkout:
   ```sh
   git -C "$CHECKOUT" merge --ff-only <short-name>
   # run the gate on master
   ```
4. Clean up: `git worktree remove .worktrees/<short-name>`, `git branch -d <short-name>` (use `-D` only after confirming the commits are ancestors of `master`), and restore any temporary `.git/info/exclude` entry.
5. Push to GitHub. He expects finished work to be pushed ("did u push your work, if not, do it"); if the VPS remote is down, "just push to github".

## Remote names (they differ per repo)

| repo | GitHub | dev-mf VPS (`ubuntu@100.84.203.95:/code/anywaye/<repo>`) |
|---|---|---|
| boax | `origin`, `github` | `vps` |
| any | `github` | `origin` — here `origin` is the VPS, so push with `git push github master` |
| identity, website, billing | `origin` | `vps` |
| harness | `origin` (`upstream` = anomalyco/opencode) | — |

Before pushing, confirm with `git remote -v`; never assume `origin` is GitHub.