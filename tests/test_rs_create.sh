#!/usr/bin/env bash
# FEAT-025, phases 37 and 38: create in Rust (rs/create), by their contract.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-create.test.js rs-create-finish.test.js rs-create-orders.test.js
