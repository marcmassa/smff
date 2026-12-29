#!/usr/bin/env bash
# R3 of FEAT-023. A command in two copies of a project, one with each language.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_twins.py "$@"
