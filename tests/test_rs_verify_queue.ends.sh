#!/usr/bin/env bash
# FEAT-024 T42. Detached workers and lock handoffs in private repositories.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
if [ "${1:-}" = --mutations ]; then exec python3 -B tests/test_rs_verify_queue.mutations review; fi
exec python3 -B tests/test_rs_verify_queue.ends.py "$@"
