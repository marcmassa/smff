#!/usr/bin/env bash
# check.sh — SMFF verification and environment initialization
# Usage: ./check.sh [--quiet] [--verbose] [--py-only] [--ts-only] [--go-only] [--spec-only] [--fresh] [--full] [--group NAME] [--no-color]
# Register project checks in .agents/agentic.json under quality_checks.

set +o posix # with POSIXLY_CORRECT in the environment, Bash 3.2 does not read `< <(` in its modules
set -uo pipefail
# Command substitution would strip trailing newlines from the project name.
if [[ $0 == */* ]]; then CDPATH= cd -- "${0%/*}/" || exit 2; fi
ROOT_DIR=$PWD

if [[ -z "${HARNESS_CHECK_SESSION:-}" ]]; then
	python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || {
		echo "SMFF needs Python 3.10 or later, first in PATH; $(command -v python3 || echo python3) is $(python3 --version 2>/dev/null || echo missing)" >&2
		exit 2
	}
	exec python3 "$ROOT_DIR/.agents/lib/check_resources.py" "$BASH" "$ROOT_DIR/check.sh" "$@"
fi

check_dir="$ROOT_DIR/.agents/lib/checks"
check_modules=(
	options modules project adapters workflow progress
	agents infrastructure hooks steering suites
	result
)
# Validate the complete list before running any checks.
for check_module in "${check_modules[@]}"; do
	check_path="$check_dir/$check_module.sh"
	if [[ ! -f "$check_path" || ! -s "$check_path" ]] || ! "$BASH" -n "$check_path"; then
		echo "check.sh: missing or invalid module $check_path" >&2
		exit 2
	fi
done
CHECK_GROUP=""
for check_module in "${check_modules[@]}"; do
	# With --group, which `options` reads, only the project checks: no other section and no result of a delivery.
	[[ -z "$CHECK_GROUP" || "$check_module" == project ]] || continue
	# shellcheck source=/dev/null
	source "$check_dir/$check_module.sh" || exit 2
done
exit "$EXIT_CODE"
