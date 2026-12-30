#!/bin/bash
# Runs the hooks of the project (.agents/agentic.json, `hooks`) for one event: its canonical source is .agents/lib/hook-runner.sh.
#   hooks/run-hooks.sh <event> [--feature-id ID] [--feature-name NAME] [--agent-name NAME]
[[ $0 = */* ]] && here="${0%/*}/.." || here=..
unset ROOT_DIR # the project is the one of this file
[ -f "$here/.agents/bootstrap.sh" ] || { echo "No hook was run: $here/.agents/bootstrap.sh is missing. Restore it from Git" >&2; exit 2; }
exec "$BASH" "$here/.agents/bootstrap.sh" run-hooks "$@"
