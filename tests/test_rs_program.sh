#!/usr/bin/env bash
# FEAT-025: the store of the program, its launcher and rs/build.sh. isolated.sh changes HOME: keep where Rust is.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-program.test.js rs-build.test.js
