#!/usr/bin/env bash
# FEAT-025: the page of the panel in Rust in a real browser, and what its server gives to nobody else.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-page.test.js rs-page-server.test.js
bun_tests rs-page-move.test.js # rs-page.js opens one Chrome in each process
bun_tests rs-page-map.test.js
bun_tests rs-page-agents.test.js
bun_tests rs-page-chain.test.js
