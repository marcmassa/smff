#!/usr/bin/env bash
# Keep the location of the installed toolchain when isolated.sh changes HOME.
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
. "$(dirname "$0")/isolated.sh"
python3 "$(dirname "$0")/test_program_projects.py" "$@"
