#!/usr/bin/env bash
# R10 of FEAT-024. The folder that stays between two checks of the Rust makes no fault pass.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
python3 -B tests/rust_check.py --tools
exec python3 -B tests/test_rust_kept.py "$@"
