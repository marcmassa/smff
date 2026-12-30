#!/usr/bin/env bash
# check.sh — the checks of this project, which the program runs.
# Usage: ./check.sh [--quiet] [--verbose] [--py-only] [--ts-only] [--go-only] [--spec-only] [--fresh] [--full] [--group NAME] [--no-color]
# Register project checks in .agents/agentic.json under quality_checks.
if [[ $0 == */* ]]; then CDPATH= cd -- "${0%/*}/" || exit 2; fi
unset ROOT_DIR # it checks the project where it is, whatever the environment says
[ -f .agents/bootstrap.sh ] || { echo "check.sh: .agents/bootstrap.sh is missing: restore it from Git, or with update-plan in your SMFF checkout" >&2; exit 2; }
exec "$BASH" .agents/bootstrap.sh check "$@"
