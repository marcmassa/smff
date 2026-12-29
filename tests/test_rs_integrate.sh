#!/usr/bin/env bash
# FEAT-024 T44. The program and every repository live in the private suite home.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
case "${1:-}" in
    --mutations) shift; exec python3 -B tests/test_rs_integrate.mutations "$@" ;;
esac
exec python3 -B tests/test_rs_integrate.py "$@"
