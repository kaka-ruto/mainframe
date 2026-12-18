#!/bin/sh
# Install chrome-devtools-mcp once at a stable path and write a wrapper that runs
# it with an absolute node path. No npx at runtime: parallel npx launches race
# the package's bin link and fail with "sh: 1: chrome-devtools-mcp: not found".
set -eu

VERSION=1.17.0
ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/mainframe/chrome-devtools-mcp"
BIN="$HOME/.local/bin/chrome-devtools-mcp"
PKG="$ROOT/node_modules/chrome-devtools-mcp"
ENTRY="$PKG/out/Default/gen/src/bin/chrome-devtools-mcp.js"

case "$ROOT" in
  /*) ;;
  *) ROOT="$PWD/$ROOT"; PKG="$ROOT/node_modules/chrome-devtools-mcp"; ENTRY="$PKG/out/Default/gen/src/bin/chrome-devtools-mcp.js" ;;
esac

if ! NODE=$(command -v node 2>/dev/null); then
  echo "ensure-mcp: node not found in PATH; install Node.js first" >&2
  exit 1
fi
if ! NPM=$(command -v npm 2>/dev/null); then
  echo "ensure-mcp: npm not found in PATH; install npm first" >&2
  exit 1
fi
case "$NODE" in
  /*) ;;
  *) NODE="$(cd "$(dirname "$NODE")" && pwd)/$(basename "$NODE")" ;;
esac

# chrome-devtools-mcp@$VERSION engines: node ^20.19 || ^22.12 || >=23.
node_too_old() {
  echo "ensure-mcp: node $NODE_VER does not satisfy chrome-devtools-mcp@$VERSION engine (need ^20.19 || ^22.12 || >=23)" >&2
  exit 1
}
NODE_VER=$("$NODE" --version 2>/dev/null | sed 's/^v//')
NODE_MAJOR=$(printf '%s' "$NODE_VER" | cut -d. -f1)
NODE_MINOR=$(printf '%s' "$NODE_VER" | cut -d. -f2)
case "$NODE_MAJOR" in
  ''|*[!0-9]*) echo "ensure-mcp: cannot parse node version '$NODE_VER'" >&2; exit 1 ;;
esac
case "$NODE_MINOR" in
  ''|*[!0-9]*) NODE_MINOR=0 ;;
esac
case "$NODE_MAJOR" in
  20) [ "$NODE_MINOR" -ge 19 ] || node_too_old ;;
  22) [ "$NODE_MINOR" -ge 12 ] || node_too_old ;;
  *)  [ "$NODE_MAJOR" -ge 23 ] || node_too_old ;;
esac

installed_version() {
  [ -f "$PKG/package.json" ] || return 0
  "$NODE" -p "require('$PKG/package.json').version" 2>/dev/null || true
}

if [ ! -f "$ENTRY" ] || [ "$(installed_version)" != "$VERSION" ]; then
  echo "ensure-mcp: installing chrome-devtools-mcp@$VERSION into $ROOT"
  mkdir -p "$ROOT"
  "$NPM" install --prefix "$ROOT" --no-audit --no-fund "chrome-devtools-mcp@$VERSION"
fi

[ -f "$ENTRY" ] || { echo "ensure-mcp: $ENTRY missing after install" >&2; exit 1; }
[ -f "$PKG/package.json" ] || { echo "ensure-mcp: package.json missing after install" >&2; exit 1; }
[ "$(installed_version)" = "$VERSION" ] || { echo "ensure-mcp: installed version is not $VERSION" >&2; exit 1; }

mkdir -p "$HOME/.local/bin"
cat > "$BIN" <<EOF
#!/bin/sh
exec "$NODE" "$ENTRY" "\$@"
EOF
chmod 700 "$BIN"
[ -x "$BIN" ] || { echo "ensure-mcp: $BIN is not executable" >&2; exit 1; }

echo "ensure-mcp: chrome-devtools-mcp@$VERSION ready at $ENTRY"
echo "ensure-mcp: wrapper ready at $BIN"
