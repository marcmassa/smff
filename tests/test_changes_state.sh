#!/usr/bin/env bash
# What `changes` lists, how one change is, what is said of it, its save, and its next steps (FEAT-015; FEAT-025, T10). The looking itself is
# in test_changes.sh.
#     test_changes_state.sh [texts|NAME ...]    all of it, or tests/bun/changes-NAME.test.js
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}" CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
CHANGES_SMFF=$(cd "$ROOT_DIR" && SMFF_BUILT_FOR=$$ bun tests/bun/changes.js) || exit 2 # one build for all
export CHANGES_SMFF
# This is no test of bun.
texts() { (cd "$ROOT_DIR" && bash tests/changes_texts.sh "$CHANGES_SMFF"); }
[ "${1:-}" != texts ] || { texts; exit; }
failed=0
if [ $# -eq 0 ]; then
	texts || failed=1
	set -- next save remarks planted between said lost ways list one killed module # the longest first
fi
set -- "${@/#/changes-}"
bun_beside "${@/%/.test.js}" || failed=1
exit "$failed"
