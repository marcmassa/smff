#!/usr/bin/env bash
# FEAT-029: who follows a talk, and its gate, with an invented CLI. The unit tests are in rs/talk/tests/unit.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_beside rs-talk.test.js rs-talk-ask.test.js rs-talk-later.test.js rs-talk-codex.test.js
