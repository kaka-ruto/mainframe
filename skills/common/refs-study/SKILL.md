---
name: refs-study
description: Shallow-clone an external project into the local refs directory and study it, usually to compare it with what anywaye is building. Refs live at $HOME/code/refs on the Mac and /code/refs on dev-mf (orgs like anomalyco, gastown, orca, frp). Use when the user says "clone X into refs", "study X", "compare X to anywaye", or asks how another project solves a problem anywaye has.
---

# Reference study workflow

Resolve the refs root (`REFS`):
- Mac: `$HOME/code/refs` (normally `/Users/kaka/code/refs`).
- dev-mf: `/code/refs`.

```sh
REFS=$(test -d /code/refs && echo /code/refs || echo $HOME/code/refs)
```

## Clone

```sh
git clone --depth 1 https://github.com/<org>/<repo> "$REFS/<repo>"
```

- Directory name = repo name. Use the org name when several repos of one org are (or will be) cloned; `refs/anomalyco` holds opencode, opencode-rune, opentunnel, openauth, models.dev and browse. The user renamed `refs/opencode` to `refs/anomalyco` to match the GitHub account, so do this proactively.
- Build binaries only when a test needs them (frp: build `frps`/`frpc` into `$REFS/fatedier/frp/bin`).
- Do only what was asked. When the instruction is a rename or a clone, do exactly that — no extra reorganisation.

Already present (check before cloning): agentclientprotocol, anomalyco, bjesus, fatedier (frp 0.72), gastown, hahahehe-coder, jdormit, opencolin, orca, pRizz, prokube.

## Study

For a comparison, launch parallel research agents: one on the reference project, one on the anywaye code under the local checkout root (`$HOME/code/anywaye` on the Mac, `/code/anywaye` on dev-mf). Ask each for architecture, core concepts, workflows, what is novel, and file:line evidence. Read-only.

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