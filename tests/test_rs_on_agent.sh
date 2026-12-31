#!/usr/bin/env bash
# FEAT-025: the hook `on-agent` through the launcher, in a session of a person. FEAT-027: the titles of sub-agents. isolated.sh changes HOME: keep where Rust is.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests rs-on-agent.test.js rs-titles.test.js
