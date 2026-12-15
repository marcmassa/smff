#!/usr/bin/env bash
# check.sh — Harness SDD verification and environment initialization
# Usage: ./check.sh [--quiet] [--verbose] [--py-only] [--ts-only] [--go-only] [--spec-only] [--fresh] [--no-color]
# Register project checks in .agents/agentic.json under quality_checks.

set -uo pipefail
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)" || exit 2
cd "$ROOT_DIR" || exit 2

if [[ -z "${HARNESS_CHECK_SESSION:-}" ]]; then
	exec python3 "$ROOT_DIR/.agents/lib/check_resources.py" "$BASH" "$ROOT_DIR/check.sh" "$@"
fi

check_dir="$ROOT_DIR/.agents/lib/checks"
check_modules=(
	options project adapters workflow progress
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
for check_module in "${check_modules[@]}"; do
	# shellcheck source=/dev/null
	source "$check_dir/$check_module.sh" || exit 2
done
exit "$EXIT_CODE"
