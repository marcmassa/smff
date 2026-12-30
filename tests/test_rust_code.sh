#!/usr/bin/env bash
# R10 of FEAT-024. The Rust itself: format, clippy, every test, the program and the limits. What is identical is not compiled
# again: it stays in a folder of the person, outside every checkout. --fresh begins from nothing. Without TMPDIR it is in /tmp,
# and rust-check.js refuses it if it is of another person, open to others or a link.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
[ -n "${SMFF_SUITE_PARENT:-}" ] || export RUST_KEPT="${TMPDIR:-/tmp}/smff-rust-$(id -u)"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
command -v bun >/dev/null || { echo "bun is not on this machine: these tests need it (https://bun.sh)" >&2; exit 2; }
exec bun tests/bun/rust-check.js "$@"
