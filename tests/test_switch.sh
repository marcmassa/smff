#!/usr/bin/env bash
# R6 to R9 of FEAT-023. An update that brings a command in Rust, and the way back.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
# With `switch`, `together` or `cut` first, only that file, and of it only the tests that are named.
names=(switch together cut)
[ $# -eq 0 ] || { names=("$1"); shift; }
for name in "${names[@]}"; do
	case "$name" in switch) file=test_switch.py ;; *) file="test_switch_$name.py" ;; esac
	python3 -B "tests/$file" "$@"
done
