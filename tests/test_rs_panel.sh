#!/usr/bin/env bash
# FEAT-025, phases 39 to 43: the panel in Rust (rs/panel), asked from outside.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-panel.test.js rs-panel-queue.test.js rs-panel-dead.test.js rs-panel-decide.test.js rs-panel-update.test.js rs-panel-orders.test.js rs-panel-talk.test.js rs-panel-create.test.js rs-panel-map.test.js rs-panel-chain.test.js panel-markdown.test.js panel-functions.test.js
