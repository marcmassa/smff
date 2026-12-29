#!/usr/bin/env bash
# R3, R6, R8, R10 and R11 of FEAT-023. The hook that is served by the program, and a project without it.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
if [ $# -gt 0 ]; then
	python3 -B "$@" # tests/test_on_agent.py BotherTests
	exit
fi
python3 -B tests/test_on_agent.py
python3 -B tests/test_on_agent_hard.py
python3 -B tests/test_on_agent_without.py
