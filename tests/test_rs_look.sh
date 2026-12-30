#!/usr/bin/env bash
# FEAT-025, phases 40 and 41: a folder, the projects under one and the list of the panel, in Rust (rs/look), by the contract of the panel.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-look.test.js rs-look-list.test.js
