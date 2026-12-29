#!/usr/bin/env bash
# Mainframe git hook dispatcher.
#
# Installed (via git init.templateDir) into each repo's .git/hooks as
# pre-commit, post-checkout and post-merge, plus run-hooks.sh. For a hook of
# type <hook_type> it runs every executable <hooks>/<name>.<hook_type> in the
# mainframe checkout and propagates a non-zero result.
#
# Portable across macOS and Linux: bash (not sh), $HOME/code (not ~/Code),
# a missing hooks directory is not an error, and the colors are optional.
set -u

hook_type="$(basename "$0")"

# Locate the mainframe git/hooks directory: first the repo-local path next to
# this git checkout, then the standard $HOME path on either case-sensitive or
# case-insensitive filesystems.
candidate_hooks=""
for candidate in \
  "${MAINFRAME_HOOKS_DIR:-}" \
  "$HOME/code/kaka-ruto/mainframe/git/hooks" \
  "$HOME/Code/kaka-ruto/mainframe/git/hooks"
do
  if [ -n "$candidate" ] && [ -d "$candidate" ]; then
    candidate_hooks="$candidate"
    break
  fi
done

if [ -z "$candidate_hooks" ]; then
  exit 0
fi

status=0
shopt -s nullglob
for hook in "$candidate_hooks"/*."$hook_type"; do
  [ -x "$hook" ] || continue
  printf '\nExecuting %s\n' "$hook"
  "$hook" || status=1
done

if [ "$status" -ne 0 ]; then
  printf '\nCommit Failed.\n'
fi

exit "$status"
