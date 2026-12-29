#!/usr/bin/env bash
# R1, R2 of FEAT-023. Which files of a project still have Python, and that what was ported is not changed alone.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_ported.py "$@"
