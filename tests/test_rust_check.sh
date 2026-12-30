#!/usr/bin/env bash
# R10 of FEAT-024. What the check of the Rust refuses, and that the folder that stays makes no fault pass.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rust-check.test.js
