#!/usr/bin/env bash
# What `rs/changes` says of a change. No agent program and no server: an `origin` is a folder of the test.
#     test_changes.sh [runs|shown|hidden|limit [Class.test ...]]    all of it, or one part
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
part() { python3 -B tests/test_rs_base_limit.py python3 -B "tests/test_changes_$1.py" "${@:2}"; }
if [ $# -gt 0 ]; then
	part "$@"
	exit
fi
PYTHONPATH=tests python3 -B -c 'import test_changes_support; test_changes_support.build()' # one build for all
part limit & # it only waits
limit=$!
failed=0
part runs || failed=1
part shown || failed=1
part hidden || failed=1
wait "$limit" || failed=1
exit "$failed"
