---
name: zcode-chats
description: Find and read ZCode chats on this machine (Mac or dev-mf). ZCode is a separate agent app with its own CLI data under ~/.zcode, not the OpenCode database. Use when the user asks to access, find, summarize or export a ZCode chat or session (ids like sess_<uuid>), or says "zcode chats".
---

# ZCode chats on this machine

ZCode is not OpenCode. Its CLI data lives under `~/.zcode` on both the Mac and dev-mf:

- **Metadata and messages:** `~/.zcode/cli/db/db.sqlite` — tables include `session`, `message`, `part`, `session_entry`, `input_history`, `todo`. `session` has `id`, `parent_id`, `title`, `directory`, `time_created`/`time_updated` (ms since epoch), `last_outcome`.
- **Full model I/O transcripts:** `~/.zcode/cli/rollout/model-io-<session-id>.jsonl` — one record per LLM request, each embedding the whole conversation so far, so files reach tens of MB.
- **Workspaces:** `~/.zcode/workspace/`.
- Desktop app data at `~/Library/Application Support/ZCode` exists only on macOS; dev-mf has CLI data only.

## Find a chat

```sh
# by id
sqlite3 ~/.zcode/cli/db/db.sqlite \
  "select id,title,parent_id,directory,datetime(time_created/1000,'unixepoch'),last_outcome from session where id='<id>';"

# by title keyword
sqlite3 ~/.zcode/cli/db/db.sqlite \
  "select id,title,datetime(time_updated/1000,'unixepoch') from session where title like '%<word>%' order by time_updated desc;"
```

A non-empty `parent_id` means the chat is a fork of another session. `last_outcome = error` usually means the last request failed (for example "no prepaid balance").

## Read it

- Take the latest complete record in `model-io-<id>.jsonl` and extract only the user and assistant turns from its embedded message list. Never print raw records.
- For long chats, summarize per topic first and offer the full transcript or one part.

If the id is not in `~/.zcode`, it may be an OpenCode session instead (storage under `~/.local/share/opencode/`, ids like `ses_…`). Check there if the directory exists on this machine before concluding the chat is missing.