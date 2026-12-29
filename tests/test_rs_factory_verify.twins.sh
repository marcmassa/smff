#!/usr/bin/env bash
# FEAT-024 R2 to R8, phase 20. The verification tree, compared with that of Python. Only a temporary copy includes the program that asks.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_rs_factory_twins.py "$@"
