#!/usr/bin/env bash
# R3 and R8 of FEAT-023. `on-agent` in Rust, by itself: without `bootstrap.sh` nor the launcher, which are of test_on_agent.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
if [ $# -gt 0 ]; then
	python3 -B "$@" # tests/test_rs_log_safe.py HostileTests
	exit
fi
PYTHONPATH=tests python3 -B -c 'import test_rs_log; test_rs_log.setUpModule()' # one build for the two
python3 -B tests/test_rs_log_safe.py &
other=$!
failed=0
python3 -B tests/test_rs_log.py || failed=1
wait "$other" || failed=1
exit "$failed"
