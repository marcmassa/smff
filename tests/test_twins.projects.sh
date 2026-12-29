#!/usr/bin/env bash
# FEAT-024. Keep the fixture checks independent of the listener build and replay.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")"
exec python3 -B -m unittest twins.gate_checks twins.comparison_checks "$@"
