#!/usr/bin/env bash
# FEAT-025, phases 17 to 20: the setup in Rust (rs/render), by its contract.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests setup.test.js setup-yours.test.js setup-init.test.js setup-first.test.js
