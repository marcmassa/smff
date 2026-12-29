#!/usr/bin/env bash
# FEAT-024. Who judges, what is not absence, whose environment Git has, and what clippy refuses in a unit.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
[ $# = 0 ] || exec python3 -B tests/test_rs_judge.py "$@"
python3 -B tests/test_rs_judge.py
python3 -B tests/test_rs_worktrees.py
exec python3 -B tests/test_rs_unseen.py
