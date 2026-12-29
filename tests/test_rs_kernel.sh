#!/usr/bin/env bash
# R3 of FEAT-023. What every file of rs/kernel uses, and the way in which their suites ask both languages.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_rs_kernel.py "$@"
