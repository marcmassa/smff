#!/usr/bin/env bash
# FEAT-025, phases 30 to 32: the briefs in Rust (rs/briefs), by their contract.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-briefs.test.js rs-briefs-phases.test.js rs-briefs-review.test.js
