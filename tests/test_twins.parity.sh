#!/usr/bin/env bash
# R3 of FEAT-023. The same question to every project of the twins, one with each language.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_twins.parity.py "$@"
