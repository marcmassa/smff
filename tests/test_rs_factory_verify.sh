#!/usr/bin/env bash
# FEAT-025, T9: a result is of its commit, and its queue loses nothing, with the program in Rust.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-factory-verify.test.js rs-factory-queue.test.js
