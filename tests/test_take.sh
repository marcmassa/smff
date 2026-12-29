#!/usr/bin/env bash
# R4 and R5 of FEAT-023. Making the file of the program for another computer, and taking it.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
export SMFF_TEST_CRATES="$TMPDIR/crates"
python3 -B tests/rust_crates.py "$BASE_REGISTRY" "$SMFF_TEST_CRATES"
if [ $# -gt 0 ]; then
	python3 -B "$@" # tests/test_take_safe.py StoreTests
	exit
fi
for suite in test_take.py test_take_safe.py test_take.pack.py; do python3 -B "tests/$suite"; done
