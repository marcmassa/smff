#!/usr/bin/env bash
# R2 and R3 of FEAT-023. The events and Git in `rs/kernel`, asked to both languages.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
export HARNESS_TELEMETRY=off
exec python3 -B tests/test_rs_base_limit.py python3 -B tests/test_rs_events.py "$@"
