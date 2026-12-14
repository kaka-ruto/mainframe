#!/bin/sh
# Install @infisical/mcp once at a stable path and write a wrapper that runs it
# with an absolute node path. No npx at runtime: parallel npx launches race the
# package's bin link and fail with "sh: 1: mcp: not found".
set -eu

VERSION=0.1.0
ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/mainframe/infisical-mcp"
BIN="$HOME/.local/bin/infisical-mcp"
PKG="$ROOT/node_modules/@infisical/mcp"
ENTRY="$PKG/dist/index.js"

case "$ROOT" in
  /*) ;;
  *) ROOT="$PWD/$ROOT"; PKG="$ROOT/node_modules/@infisical/mcp"; ENTRY="$PKG/dist/index.js" ;;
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

installed_version() {
  [ -f "$PKG/package.json" ] || return 0
  node -p "require('$PKG/package.json').version" 2>/dev/null || true
}

if [ ! -f "$ENTRY" ] || [ "$(installed_version)" != "$VERSION" ]; then
  echo "ensure-mcp: installing @infisical/mcp@$VERSION into $ROOT"
  mkdir -p "$ROOT"
  npm install --prefix "$ROOT" --no-audit --no-fund "@infisical/mcp@$VERSION"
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

echo "ensure-mcp: @infisical/mcp@$VERSION ready at $ENTRY"
echo "ensure-mcp: wrapper ready at $BIN"