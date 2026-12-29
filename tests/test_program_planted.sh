#!/usr/bin/env bash
# isolated.sh changes HOME: keep where the toolchain and the downloaded crates are. The tests use a copy of the crates.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
export SMFF_TEST_CRATES="$TMPDIR/crates"
python3 "$(dirname "$0")/rust_crates.py" "$BASE_REGISTRY" "$SMFF_TEST_CRATES"
python3 "$(dirname "$0")/test_program_planted.py" "$@"
