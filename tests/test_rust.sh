#!/usr/bin/env bash
# FEAT-021, FEAT-024. Each fault of the Rust is seen. test_rust_code.sh checks the Rust itself, test_rust_kept.sh the folder that stays.
# Keep the locations before isolated.sh replaces HOME. Only copies go to Cargo.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
python3 -B tests/rust_check.py --tools
exec python3 -B tests/test_rust.py "$@"
