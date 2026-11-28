#!/usr/bin/env bash
set -e

# Ensure ~/.local/bin is on PATH
export PATH="$HOME/.local/bin:$PATH"

# Install the real OpenCode Browse binary if missing or if it's a wrong substitute
# (e.g. a Playwright wrapper). The real binary is a Mach-O/ELF executable.
need_install=0
if [ ! -f "$HOME/.local/bin/browse" ]; then
    need_install=1
elif file "$HOME/.local/bin/browse" 2>/dev/null | grep -qi "script\|text"; then
    echo "Warning: ~/.local/bin/browse is a script, not the real OpenCode Browse binary."
    need_install=1
elif ! "$HOME/.local/bin/browse" --version 2>/dev/null | grep -qE "^[0-9]+\."; then
    need_install=1
fi

if [ "$need_install" = "1" ]; then
    echo "Installing OpenCode Browse (real browser, via extension)..."
    npx -y @opencode/browse install
fi

echo "browse MCP available at $(command -v browse) ($(browse --version 2>/dev/null))"
echo ""
echo "Reminder: the Chrome extension must be installed and paired for 'existing browser' to work."
echo "  Chrome Web Store: https://chromewebstore.google.com/detail/mfnicocicmmlkpjnaffgihfjkdjg"
echo "  Pair with: browse status  (or browse pair)"
EOF
chmod +x /Users/kaka/code/kaka-ruto/mainframe/mcp/servers/browse/install.sh
cat /Users/kaka/code/kaka-ruto/mainframe/mcp/servers/browse/install.sh