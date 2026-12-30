#!/usr/bin/env bash
# FEAT-025, phases 33 to 36: the orders in Rust, next to those of the Python. The unit tests are in rs/orders/tests/unit.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_beside rs-orders-follow.test.js rs-orders.test.js rs-orders-clis.test.js rs-orders-command.test.js rs-orders-stop.test.js
