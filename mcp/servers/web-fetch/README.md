# web-fetch

MCP server + CLI that reads any web page as clean Markdown for AI agents.

## Dependencies

- Python 3.10+
- Static tiers (installed by install.sh): httpx, trafilatura, curl_cffi
- JS-rendering tier: `browser-api` plus a paired Chrome extension on a desktop

## Headless machines

Tiers 1, 2 and 2.5 work without a browser, so dev-mf can fetch normal pages.
Tier 3 uses `browser-api` to drive the user's real Chrome through its extension;
it needs a paired desktop browser and is unavailable on a headless VPS.
Installing Chromium on the VPS does not enable this tier. `capture_page` is not
supported with the browser-api backend — use the `browse` MCP on the Mac for
screenshots.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/anywaye/web-fetch/master/install.sh | sh
```

## Secrets

None.

## Test

```bash
mf mcp test web-fetch
```
