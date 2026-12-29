#!/usr/bin/env bash
# R10. Build from the workspace alone, then give both implementations the same fixtures.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
root="$(cd "$(dirname "$0")/.." && pwd -P)"
work="$(mktemp -d "$TMPDIR/base.XXXXXX")"
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir cargo rs home
python3 "$root/tests/rust_crates.py" "$BASE_REGISTRY" cargo/registry
# Cargo reads every member of the workspace. A target can be large.
(cd "$root/rs" && tar -cf - --exclude ./target .) | tar -xf - -C rs
run() {
    env -i HOME="$work/home" TMPDIR="$TMPDIR" RUSTUP_HOME="$RUSTUP_HOME" PATH="$PATH" \
        CARGO_HOME="$work/cargo" CARGO_NET_OFFLINE=true GIT_CONFIG_NOSYSTEM=1 \
        GIT_CONFIG_GLOBAL=/dev/null python3 -B "$root/tests/test_rs_base_limit.py" "$@"
}
test_base() {
    run cargo test --manifest-path rs/Cargo.toml -p base --offline --locked -j 4 "$@"
}
test_base

# Only this temporary integration test sees the panel. Its shared.rs declares
# precisely the standalone modules, so there is no second dependency graph.
mkdir -p rs/base/tests/panel
cp "$root"/panel-rs/src/{chars*,digest,error,files,git,json*,order_guard,process,text}.rs rs/base/tests/panel/
sed 's|../src/|panel/|g' "$root/panel-rs/tests/shared.rs" > rs/base/tests/parity.rs
cat "$root/tests/test_rs_base.rs" >> rs/base/tests/parity.rs
run git init -q shop
printf 'one\n' >shop/file
run git -C shop add file
printf 'two\n' >shop/file
run git -C shop config filter.a=b.clean cat
test_base --test parity -- compare_panel

mkdir -p rs/base/examples
cp "$root/tests/test_rs_base_probe.rs" rs/base/examples/read.rs
run cargo build --manifest-path rs/Cargo.toml -p base --example read --offline --locked -j 4
run python3 -B "$root/tests/test_rs_base.py" "$work/rs/target/debug/examples/read"
