#!/usr/bin/env bash
# FEAT-024 T47/T48. Each story gets private repositories, a private store and its own check turns.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_rs_story.py "$@"
