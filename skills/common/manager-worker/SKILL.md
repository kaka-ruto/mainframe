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
- **Does not ask questions.** Current OpenCode has no cross-session question notification for independent sessions. If blocked, the worker stops and puts the blocker in its final message (see `prompts/worker.md`); the manager answers by prompting the same session.
- One brief = one worker = one session; **no nested agents or subagents** from a worker. If a task is too big, split it into more packets.
- Tests only what the change touches; the full gate on the merged result is the manager's job.

## Session lifecycle (works today)

- **New task, no relevant context → `tools.opencode.session.create({ title, directory, agent?, model?, prompt? })`.** The directory must already exist; each worker gets its own worktree directory. Manager-worker work uses independent sessions (`create` / `prompt` / `fork`), never subagents or child sessions.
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

- **Default worker model: `opencode-go/hy4-flash`** (provider `opencode-go`). The manager passes it as `model` to `tools.opencode.session.create`; per task it may pass a different verified model there to override the default. This is manager-side configuration only — the worker prompt never mentions a model.
- **Verify a model before using it:** `tools.opencode.models({ query, provider })` and use the exact `providerID/modelID`. Never infer an ID from a suffix or alias. If a model is unavailable or rate-limited, report to the user — no silent substitution.
- This is a worker-only default. The manager's model is set by the session and is never configured or switched by this skill.

## Prompts (files, not inline text)

Three prompt files live beside this skill under `prompts/`:

- `prompts/manager.md` — the manager launcher. Start the manager with this file plus this skill loaded; it repeats no skill rules.
- `prompts/worker.md` — the complete, self-contained worker base rules. No model, no task fields, no extra files.
- `prompts/brief.md` — task brief template with only GOAL, DONE MEANS, CARRY THIS CONTEXT, VERIFY WITH, AVOID. No model, no rules.

Construction (do it once, exactly):

1. The manager gets `prompts/manager.md` + the `manager-worker` skill; there is no overlap between them.
2. For each worker, the manager reads `prompts/worker.md`, fills every field in `prompts/brief.md`, and concatenates the two — worker rules first, brief second — into one prompt.
3. Send that prompt as `prompt` to `tools.opencode.session.create({ directory, model, prompt })`, or as `text` to `tools.opencode.session.prompt({ sessionID, text })` for a follow-up/fork.
4. Never paste SKILL.md content into a worker prompt, and never restate base rules in the brief. The worker receives `worker.md` + the filled brief exactly once; its model is set by the manager through `model` and is not mentioned in the prompt.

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

- Manager choosing/configuring its own model, or passing a `model` to `session.create` that was not verified with `tools.opencode.models`.
- A worker asking a question in-session and being left parked; a worker pushing/publishing/merging; a worker spawning a subagent.
- Reusing a session whose history is irrelevant instead of creating/forking; claiming event-driven wake or question notifications exist.
- Trusting "tests pass" without the command and exit code; merging an unreviewed or stale branch; skipping the re-gate.
- Secrets in a prompt, chat or commit; asking a human for a PAT; pushing/deploying without authorization.
