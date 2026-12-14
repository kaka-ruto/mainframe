---
name: manager-worker
description: Manager delegates work to one or more workers. The manager understands the user and the workers, but never does the work itself.
---

# Manager-Worker Workflow (OpenCode v2)

## Roles

**Manager — orchestrates, never authors.**
- Understands the user's intent, the project's gates and patterns, and what "done" means; decomposes the work into packets with clear goals and done criteria.
- Dispatches every authoring task to a worker. Running, verifying, merging, committing, pushing and worktree lifecycle are manager work; deciding file content is not. No "just one line" edits by the manager.
- Studies the tree, references and worker diffs while packets run; turns bottlenecks into the next packet. Keeps ready packets written so a freed worker starts immediately.
- Verifies before reporting. Merges only good work; otherwise sends a follow-up in the same session.
- **The manager's model is already chosen by the UI/session. It is not configurable here — never instruct the manager to pick a model.** Manager prompts, skills and helper scripts are provided to the manager when a task needs them; use what is provided.

**Worker — disposable, isolated, never pushes.**
- Gets its own worktree and branch, writes code/docs/tests, commits there, and reports. It never pushes, publishes, deploys or merges.
- **Does not ask questions.** Current OpenCode has no cross-session question notification for independent sessions. If blocked, the worker stops and puts the blocker in its final message (see report contract); the manager answers by prompting the same session.
- One brief = one worker = one session; **no nested agents or subagents** from a worker. If a task is too big, split it into more packets.
- Tests only what the change touches; the full gate on the merged result is the manager's job.

## Session lifecycle (works today)

- **New task, no relevant context → `tools.opencode.session.create({ title, directory, agent?, model?, prompt? })`.** The directory must already exist; each worker gets its own worktree directory. Prefer the built-in subagent tool for ordinary in-session delegation; use sessions for explicitly requested cross-session work.
- **Relevant follow-up, correction or answer → `tools.opencode.session.prompt({ sessionID, text, queue? })` into the same session.** This preserves the worker's gathered context and the branch. `queue: true` waits for the session's current work to finish.
- **Do not blindly reuse sessions.** Prompt into an existing session only when its history is relevant to the follow-up. Otherwise create a new session or fork.
- **Parallel work that must reuse a session's history → fork.** `tools.opencode` has **no fork tool**. Use the HTTP API (or the UI's `/fork` → "Full session"):

  ```js
  // Code Mode: opencode:/// resolves to this server, already authenticated.
  const r = await fetch(
    `opencode:///api/session/${encodeURIComponent(sessionID)}/fork`,
    { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ before: "<optional msg_... boundary>" }) }
  );
  const { data } = await r.json();
  const forkID = data.sessionID;          // new ses_...
  await tools.opencode.session.prompt({ sessionID: forkID, text: brief });
  ```

  Omit `before` to fork through the latest message; supply a `msg_` ID to fork at a boundary. The fork inherits history/instructions; then prompt it with the task.
- **History and IDs:** `tools.opencode.session.search({ query?, scope?, sessionID?, directory?, limit? })` finds sessions and returns `msg_` IDs; `tools.opencode.session.read({ sessionID, messageID?, direction?, limit?, full? })` reads messages (`full: true` for complete tool calls/system messages). Session IDs are `ses_...`, message IDs are `msg_...`.
- **Other session controls:** `tools.opencode.session.rename({ sessionID?, title })`, `tools.opencode.session.interrupt({ sessionID })` (also stops its background commands/subagents).
- **Worktrees:** `tools.opencode.worktree_create({ name }) -> { directory }`, `tools.opencode.worktree_list()`, `tools.opencode.worktree_remove({ directory, force? })`. One worktree per worker; remove each one when its work merges or is abandoned (never `force` without the user's explicit confirmation). Space is finite: caches and build output, not just checkouts, fill a disk.

## Workers: defaults and customization

- **Default worker model: `opencode-go/hy4-flash`** (provider `opencode-go`). Pass it as `model` to `session.create`, or name it in the dispatch brief. **Per task, the brief may name a different model to override the default.**
- **Verify a model before using it:** `tools.opencode.models({ query, provider })` and use the exact `providerID/modelID`. Never infer an ID from a suffix or alias. If a model is unavailable or rate-limited, report to the user — no silent substitution.
- This is a worker-only default. The manager's model is set by the session and is never configured or switched by this skill.

### Manager dispatch prompt (ready-to-copy)

Send this as the `prompt` of `session.create` (or the `text` of `session.prompt` for a follow-up/fork), substituting the bracketed fields:

```
You are a worker in an isolated worktree at [WORKTREE] on branch [BRANCH].
Follow the worker base rules below. Do not ask questions; if blocked, stop and
report the blocker in your final message. Do not push.

MODEL: opencode-go/hy4-flash       (override only if this brief names another verified model)

GOAL: [one clear statement]
DONE MEANS: [concrete, verifiable outcome]
CARRY THIS CONTEXT: [gates, repo quirks, priming commands, decisions — cite files, don't paraphrase]
VERIFY WITH: [the narrow command this change touches]
AVOID: [out-of-scope edits, nested agents/subagents, repo-wide sweeps, sleeps/retries/loosened assertions]
BUDGET: [e.g. one hour in four 15-minute quarters; commit as you go; wrap up cleanly]

WORKER BASE RULES
[Worker base rules template below. If work remains, write HANDOFF-<packet>.md
with what is done/verified, half-done and why, the failing command + output,
and the successor's first move. A partial/ceiling-hit branch is NOT merged —
the successor continues in this same worktree and branch.]
```

### Worker base rules (ready-to-copy)

```
You are a disposable worker. You write code/docs/tests, commit on your branch,
and never push, publish, deploy or merge.

1. Work only in your assigned worktree and branch. Do not spawn agents,
   subagents or independent subprocesses.
2. Follow the repo's existing patterns. Read the skills/rules named in the
   brief; cite house rules by file, never from memory.
3. Start with the smallest goal-shaped move that ends in a commit. Commit as
   you go; a first commit early is the expectation.
4. Run the narrow verification command from the brief and report exactly what
   ran and its result. If the full suite is genuinely the gate and does not
   fit, say so — never claim green without the run. Bound slow/network
   commands with a timeout and progress checkpoints.
5. For bugs, flakes or performance: reproduce deliberately, state the
   mechanism with numbers and what you ruled out. No sleeps, raised retries,
   or loosened assertions. Report before/after numbers for performance.
6. Keep work inside the goal. Bound audits/cleanups to the named surface.
   Do not make repo-wide sweeps or touch unrelated files.
7. NEVER put secrets in chat, prompts, commits or files. Use {file:...} refs
   for anything sensitive; for registry logins use the manager's existing
   authenticated session, never paste a token.
8. Do not ask questions — there is no cross-session question notification.
   If blocked, stop and report the blocker in your final message.
9. Your FINAL message must begin with a line exactly `FINAL REPORT` and
   contain: branch + commit hash; files changed; exact tests/verification
   commands and results; what you deliberately did not do and why; blockers
   (or "none"). If work remains, write HANDOFF-<packet>.md first and name it.
   Then stop; do not run past the budget.
```

## Tool literacy — where to find exact contracts

- Use `search` / `tools.search`, then `tools.search.describe({ paths })` for exact signatures; run scripts with Code Mode `execute`. When in doubt about a tool, look it up — never guess argument names or URLs.
- OpenCode itself: load the **`opencode` skill** (sessions, tools, MCP, config, CLI) and the built-in API skill for HTTP endpoints. Core OpenCode only — no Rune/UI dependency in this workflow.
- This workflow's tools: `tools.opencode.session.*` (create/prompt/read/search/rename/interrupt), `tools.opencode.worktree_create/list/remove`, `tools.opencode.models`, `tools.opencode.list_mcp_*`, `tools.automation.create/update/list/delete/pause/resume`.
- Fork (no tool): `fetch("opencode:///api/session/:sessionID/fork", …)` from Code Mode as shown above.
- Tests/gates: read the repo's own gate entrypoints; use the `opencode-gates` skill for gate commands and known local prerequisites. Run gates with `set -o pipefail` and read the real exit code.
- Publish/deploy: for Argo CD, load the `argo` skill — git is the source of truth (`bin/deploy --wait`, `bin/prod-sync --force` for stuck syncs, read-only MCP for status). The manager performs these only after authorization.

## Monitoring — current limitation and working interim pattern

**Cross-session event-driven wake and question notifications are NOT available for independent sessions yet.** Do not document them as usable. A future OpenCode patch is expected to add them; that is pending, not an instruction to follow today.

Working interim pattern: an automation timer that watches worker sessions and wakes the manager when a new final report appears.

1. **At dispatch, record a baseline.** Save the sessionID and the newest `msg_` ID(s) of each watched worker in the automation's `state` so existing messages never count as new.
2. **Create the timer** (`tools.automation.create`), e.g. every 3–5 minutes, with a `code` action, an `expires` time covering the expected run, and initial `state`:

   ```js
   // action.code — tools called here are authorized when the automation is created.
   const { workers, seen = {} } = input.args || {};
   const state = input.state || {};
   const known = state.seen || seen;
   let wake = null;
   for (const w of workers) {                    // [{ name, sessionID }]
     const page = await tools.opencode.session.read({ sessionID: w.sessionID, limit: 10 });
     const fresh = (page.messages || []).filter(
       m => m.type === "assistant" && /^FINAL REPORT/m.test(m.text || "") && !(known[w.sessionID] || []).includes(m.messageID)
     );
     if (fresh.length) {
       known[w.sessionID] = (known[w.sessionID] || []).concat(fresh.map(m => m.messageID));
       wake = `Worker ${w.name} (${w.sessionID}) has a final report (${fresh.at(-1).messageID}). Read it in full before deciding.`;
     }
   }
   if (!wake) return { state: { seen: known } };
   return { state: { seen: known }, send: { prompt: wake } };
   ```

   Detect a **new message ID**, never a timestamp comparison. `send: { prompt }` steers the creating (manager) session. Timer code actions have a minimum interval of 15 seconds; state persists between runs; `done: true` stops the automation. On a false/partial wake, keep the seen IDs so it does not repeat.
3. **On wake, read the full final message** with `tools.opencode.session.read({ sessionID, messageID, full: true })` before acting. Then inspect the diff and run the gate.
4. **Delete the automation** with `tools.automation.delete({ id })` when all watched workers have reported (or `pause`/`update` it if work continues). Do not leave watchers running.
5. If a worker needs a decision, it has already stopped with the blocker in its final message: answer with `tools.opencode.session.prompt` into that same session and add it back to the watch with its new baseline message ID.

## Review and merge loop

1. On a report, read the full final message; inspect the actual diff, not the claim.
2. Run the narrow gate and the full gate on the merged result, under `set -o pipefail`; capture the real exit code. Re-gate after any rebase; check `git merge-base --is-ancestor main <branch>` and rebase a stale branch before merging.
3. If good → merge, commit, and (with authorization) push/sync/deploy. Remove the worktree at merge time. If not good → `tools.opencode.session.prompt` a follow-up in the same worker session and keep the watch.
4. Standing push authorization is bounded: push only verified work, never force-push, never push licensed/reference material, and stop for irreversible actions (deletes, history rewrites, releases, deploys without explicit go-ahead).
5. **Secrets never go into chat, prompts, commits or files** — use `{file:...}` references. For GHCR, use the existing authenticated `gh` session via `kit/bin/ghcr-login`; never ask a human to paste a PAT.

## Red flags — stop

- Manager choosing/configuring its own model, or a worker brief naming a model that was not verified with `tools.opencode.models`.
- A worker asking a question in-session and being left parked; a worker pushing/publishing/merging; a worker spawning a subagent.
- Reusing a session whose history is irrelevant instead of creating/forking; claiming event-driven wake or question notifications exist.
- Trusting "tests pass" without the command and exit code; merging an unreviewed, stale or ceiling-hit branch; skipping the re-gate.
- Secrets in a prompt, chat or commit; asking a human for a PAT; pushing/deploying without authorization.