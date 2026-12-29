#!/usr/bin/env bash
# FEAT-024 T20. Take out one protection of the hook of an edit at a time in a private copy.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_rs_checks_edit.mutations.py "$@"
