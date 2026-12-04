#!/usr/bin/env bash
# PostToolUse hook for Write|Edit: auto-fix and format the edited file with ruff
# when it is a Python file under backend/. Other files are left alone.
#
# Reads the hook payload (JSON) on stdin. Never blocks the edit: lint errors that
# ruff can't fix, and syntax errors mid-edit, are left for `make check` to report.
#
# Unused imports/variables (F401, F841) are not auto-removed here: an agent often
# adds an import in one edit and uses it in the next. `make format` still fixes them.
# --no-sync keeps the hook fast; it needs the venv from `uv sync` (see AGENTS.md).
set -euo pipefail

file=$(jq -r '.tool_input.file_path // empty')
backend="$CLAUDE_PROJECT_DIR/backend"

case "$file" in
  "$backend"/*.py) ;;
  *) exit 0 ;;
esac
[ -f "$file" ] || exit 0

ruff=(uv run --quiet --no-sync --directory "$backend" ruff)
"${ruff[@]}" check --fix --unfixable F401 --unfixable F841 --force-exclude --quiet "$file" || true
"${ruff[@]}" format --force-exclude --quiet "$file" || true
