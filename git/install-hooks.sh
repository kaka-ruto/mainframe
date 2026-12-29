#!/usr/bin/env bash
# Install the portable mainframe hook dispatcher into existing repositories.
#
# git's init.templateDir only applies to newly cloned repositories, so repos
# cloned before a template change keep an old (and on Linux, dash-incompatible)
# copy. Run this after pulling a template fix, on every machine:
#
#   git/install-hooks.sh                    # every repo under ~/code/{anywaye,konstrainc,kaka-ruto}
#   git/install-hooks.sh ~/code/anywaye/foo # specific repos
#
# A repository that sets its own core.hooksPath owns its hooks and is skipped.
set -u

src="$(cd "$(dirname "$0")" && pwd)/templates/hooks/run-hooks.sh"

if [ ! -f "$src" ]; then
  echo "install-hooks: missing $src" >&2
  exit 1
fi

install_one() {
  local repo="$1"
  [ -d "$repo" ] || return 0
  local gitmark
  gitmark="$(git -C "$repo" rev-parse --git-dir 2>/dev/null)" || return 0
  [ -n "$gitmark" ] || return 0
  local hooks_path
  hooks_path="$(git -C "$repo" config --get core.hooksPath 2>/dev/null || true)"
  if [ -n "$hooks_path" ]; then
    echo "skip (core.hooksPath set): $repo"
    return 0
  fi
  local hooks_dir
  hooks_dir="$(git -C "$repo" rev-parse --git-path hooks)"
  case "$hooks_dir" in
    /*) ;;
    *) hooks_dir="$repo/$hooks_dir" ;;
  esac
  mkdir -p "$hooks_dir"
  for name in pre-commit post-checkout post-merge; do
    cp "$src" "$hooks_dir/$name"
    chmod +x "$hooks_dir/$name"
  done
  echo "hooks installed: $repo"
}

if [ "$#" -gt 0 ]; then
  for r in "$@"; do
    install_one "$r"
  done
  exit 0
fi

for base in "$HOME/code/anywaye" "$HOME/code/konstrainc" "$HOME/code/kaka-ruto" "$HOME/code/refs"; do
  [ -d "$base" ] || continue
  for repo in "$base"/*/.git "$base"/*/*/.git; do
    [ -d "$repo" ] || continue
    install_one "${repo%/.git}"
  done
done
