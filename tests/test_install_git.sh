#!/usr/bin/env bash
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_install_git.py"
python3 "$ROOT_DIR/tests/test_export_git.py"
python3 "$ROOT_DIR/tests/test_export_texts.py"
