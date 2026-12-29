#!/usr/bin/env bash
# Keep the locations before isolated.sh replaces HOME. Only copies go to Cargo.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
python3 -B tests/rust_check.py
exec python3 -B tests/test_rust.py "$@"
