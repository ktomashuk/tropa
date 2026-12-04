#!/usr/bin/env bash
# PostToolUse hook for Write|Edit: auto-fix and format the edited file with ruff
# when it is a Python file under backend/. Other files are left alone.
#
# Reads the hook payload (JSON) on stdin. Never blocks the edit: lint errors that
# ruff can't fix are left for `make check` to report.
set -euo pipefail

file=$(jq -r '.tool_input.file_path // empty')
backend="$CLAUDE_PROJECT_DIR/backend"

case "$file" in
  "$backend"/*.py) ;;
  *) exit 0 ;;
esac
[ -f "$file" ] || exit 0

uv run --quiet --directory "$backend" ruff check --fix --quiet "$file" || true
uv run --quiet --directory "$backend" ruff format --quiet "$file"
