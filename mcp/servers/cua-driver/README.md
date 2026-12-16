# cua-driver MCP (managed)

Desktop counterpart to `browse`: Cua Driver speaks MCP over stdio and drives
native apps through the OS accessibility tree, without stealing focus.

- Registry: `mcp/registry.json`
- Agent config: `mcp/config.json`
- Fleet: enabled on the Mac; disabled on dev-mf (`fleet/dev.yml`) because it is headless.
- Skill: `skills/common/cua-driver/` (extended with `FLEET.md`).

Install: `mcp/servers/cua-driver/install.sh`. The macOS permission grants must be
made to `CuaDriver.app` (see the script's reminder); `cua-driver mcp --direct`
inherits the spawning host's TCC attribution and has no cursor overlay.
