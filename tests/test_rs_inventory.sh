#!/usr/bin/env bash
# R3 of FEAT-023. What is installed, by `rs/kernel`, asked to both languages.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
env PATH="$PATH" python3 -B tests/test_rs_base_limit.py python3 -B tests/test_rs_inventory_closed.py
exec env PATH="$PATH" python3 -B tests/test_rs_base_limit.py python3 -B tests/test_rs_inventory.py "$@"
