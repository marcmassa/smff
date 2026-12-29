#!/usr/bin/env bash
# FEAT-024 T22. Selection regressions and, on request, each protection removed separately.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
if [ "${1:-}" = --mutations ]; then exec python3 -B tests/test_rs_pace_plan.review.mutations; fi
exec python3 -B tests/test_rs_pace_plan.review.py "$@"
