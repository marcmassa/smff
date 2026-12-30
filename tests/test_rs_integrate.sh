#!/usr/bin/env bash
# FEAT-025, T9: the merges: when main moves, and what a death or a change meanwhile leaves, with the program in Rust.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-integrate.test.js rs-integrate-cuts.test.js
