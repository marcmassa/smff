#!/usr/bin/env bash
# FEAT-024; FEAT-025, T8. The checks of the project and their pace: no false pass, and nothing left at work.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-checks.test.js rs-checks-stop.test.js rs-pace.test.js rs-pace-stop.test.js
