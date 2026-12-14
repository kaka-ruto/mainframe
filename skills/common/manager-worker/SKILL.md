---
name: manager-worker
description: Manager-worker workflow, also called mw: the manager delegates work to one or more workers. The manager understands the user and the workers, but never does the work itself.
---

# Manager-Worker (alias: mw) Workflow — OpenCode v2

In this skill, mw is just another name for manager-worker. The manager orchestrates and verifies; every authoring task goes to a disposable worker in its own independent OpenCode session and worktree. The manager never authors content. This file is an index only — the working rules live in the prompt files.

## File map

| File | Read by | Contents |
| --- | --- | --- |
| `prompts/manager.md` | the manager | complete self-contained working prompt: role, sessions/fork, worktrees, worker model, dispatch, tool literacy, monitoring, review/merge, secrets, red flags |
| `prompts/worker.md` | the worker | self-contained base rules and final-report contract |
| `prompts/brief.md` | manager fills, worker receives | task fields only: GOAL, DONE MEANS, CARRY THIS CONTEXT, VERIFY WITH, AVOID |

## Loading guidance

- If asked to use mw / manager-worker as manager, read and follow this skill's `prompts/manager.md` (installed path: `~/.agents/skills/common/manager-worker/prompts/manager.md`, or the repo path `skills/common/manager-worker/prompts/manager.md`), then use this file as the index.
- Workers receive `prompts/worker.md` + the filled brief only; they never load this skill or `prompts/manager.md`.
- Non-duplication construction: the manager reads `worker.md`, fills `brief.md`, and concatenates them once into the worker prompt; no skill/index text is pasted into it and base rules are not restated in the brief. See `prompts/manager.md` for the exact dispatch steps.