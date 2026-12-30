#!/usr/bin/env bash
# What `rs/changes` sees of a change (FEAT-015; FEAT-025, T10). No agent program and no server: an `origin` is a folder of the test.
#     test_changes.sh [NAME ...]    all of it, or tests/bun/changes-NAME.test.js
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
CHANGES_SMFF=$(cd "$ROOT_DIR" && SMFF_BUILT_FOR=$$ bun tests/bun/changes.js) || exit 2 # one build for all
export CHANGES_SMFF
[ $# -gt 0 ] || set -- limit shown hidden runs
set -- "${@/#/changes-}"
bun_beside "${@/%/.test.js}"
