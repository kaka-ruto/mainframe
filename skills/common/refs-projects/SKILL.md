---
name: refs-projects
description: Clone, study, store, or look up study-only reference projects under ~/code/refs/{owner}/{repo}. Use when the user asks to compare external repos or put a third-party repo in refs.
---

# Reference projects

Study-only reference projects live at `~/code/refs/{owner}/{repo}` — always owner then repo, even when it is the only repo from that owner. Refs live at `~/code/refs` on every machine. Set `REFS=$HOME~/code/refs` as in the older skill; use the owner/repo path below for every new ref. Check the filesystem before cloning so an existing ref is never overwritten.

## Clone

```sh
git clone --depth 1 https://github.com/<owner>/<repo>.git ~/code/refs/<owner>/<repo>
```

- Shallow clone for read-only study. Never modify a cloned reference repo unless explicitly asked.
- Refs are NOT part of the mainframe. Never register them in mainframe config, worktrees, or project manifests.
- Never rename or move existing refs without an explicit request.
- Build binaries only when a test needs them.
- Do only what was asked. When the instruction is a rename or a clone, do exactly that — no extra reorganisation.
- The older `refs-study` skill used a flat layout (repo directly, or an org dir only when several repos shared an org). That layout is superseded: always owner then repo.

## Study

For a comparison, launch parallel research agents: one on the reference project, one on the anywaye code under the local checkout root `$HOME~/code/anywaye`. Ask each for architecture, core concepts, workflows, what is novel, and file:line evidence. Read-only.

## Compare

Axes that worked for Gas Town vs Orca vs anywaye:

- where work state lives
- agent identity (persistent role vs per-session)
- work queue and backpressure
- isolation and merge model
- coupling to agent CLIs
- the human's role
- verification culture

Deliver: a comparison table, where the projects agree, where they differ and what that means for anywaye, what to borrow, and what not to trade away (anywaye's sandbox isolation and attempt-fencing safety).

Record conclusions in `~/.local/share/opencode/files/memory/projects/anywaye/reference-comparisons.md` (create the path if this machine has no memory dir yet).