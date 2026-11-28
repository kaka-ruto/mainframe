# Browse MCP (OpenCode Browse)

Browser automation MCP server. Drives the user's **real** Chrome browser via a
Chromium extension + local relay — not a fresh/blank Chrome. Retains tabs,
logins, cookies and extensions.

## Prerequisites
- Chrome browser with the **OpenCode Browse extension** installed
  (Chrome Web Store: https://chromewebstore.google.com/detail/mfnicocicmmlkpjnaffgihfjkdjg)
- `~/.local/bin/browse` must be the **real** OpenCode Browse binary, NOT a
  Playwright wrapper or any other substitute. Verify with `browse --version`
  (should print a version like `0.1.5`) and `file ~/.local/bin/browse` (should
  be a Mach-O/ELF binary, not a shell script).

## Install (first machine / fresh setup)
```bash
# 1. Install the binary
npx -y @opencode/browse install   # or: npm i -g @opencode/browse && browse install
# 2. Install the Chrome extension (the command above opens the Web Store page)
# 3. Pair: run `browse status` / `browse pair` and confirm the extension connects
```
The binary updates itself from the stable channel afterwards.

## Tools
- `execute` - Run JavaScript to drive the browser
- `status` - Report relay and browser/extension connection status
- `tabs` - List, open, or close tabs

## Common pitfall (do not repeat)
Do NOT substitute `~/.local/bin/browse` with a Playwright MCP wrapper or any
other browser-automation shim. That silently breaks "use existing browser"
(logins, captcha state, tabs) and makes the MCP launch a blank Chrome instead.
If `~/.local/bin/browse` is a shell script or prints "Playwright", reinstall via
`npx -y @opencode/browse install`.

## Test
```bash
mf mcp test browse
browse status
```
