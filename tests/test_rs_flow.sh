#!/usr/bin/env bash
# FEAT-024 T37/T38. Only private test binaries serve workflow commands.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
export HARNESS_TELEMETRY=off PYTHONDONTWRITEBYTECODE=1 PYTHON_COLORS=0 COLUMNS=80
unset SMFF_ORDER
exec python3 -B tests/test_rs_flow.py "$@"
