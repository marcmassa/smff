#!/usr/bin/env bash
# FEAT-025, T8: approvals, orders, closing, two changes of state at once and one that is cut, with the program in Rust.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-flow.test.js rs-flow-asked.test.js rs-flow-cuts.test.js
