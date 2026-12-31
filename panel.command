#!/usr/bin/env bash
# The panel of SMFF, with a double click on macOS or `./panel.command` in a terminal. Closing it, or Ctrl-C, stops it.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

said=$(./.agents/bootstrap.sh panel --help 2>&1)
if [[ $? -ne 0 || $said = *./rs/build.sh* ]]; then
    command -v cargo >/dev/null || PATH=$PATH:$HOME/.cargo/bin
    if ! command -v cargo >/dev/null; then
        echo "SMFF is not built on this computer, and that needs Rust: https://rustup.rs. Install it and open this again." >&2
        exit 1
    fi
    echo "Building SMFF. It takes some minutes, only the first time and after each new version."
    ./rs/build.sh || exit 1
fi

# The address has the key of the panel. It goes to the browser in a file that only this person can read: others can see a command.
place=$(mktemp -d) || exit 1
trap 'rm -rf "$place"' EXIT
browse() {
    printf '<!doctype html><meta http-equiv="refresh" content="0;url=%s">\n' "$1" > "$place/panel.html"
    if command -v open >/dev/null; then open "$place/panel.html"; else xdg-open "$place/panel.html"; fi >/dev/null 2>&1 ||
        echo "Open that whole address in your browser."
}
./.agents/bootstrap.sh panel "$@" | {
    trap '' INT
    while IFS= read -r line; do
        printf '%s\n' "$line"
        [[ $line != "panel: http"* ]] || browse "${line#panel: }"
    done
}
