#!/usr/bin/env bash
# Updating from the panel, with small projects, also from its page.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_panel_update.py"
python3 "$ROOT_DIR/tests/test_panel_difference.py"
python3 "$ROOT_DIR/tests/test_panel_button.py"
python3 "$ROOT_DIR/tests/test_panel_newer.py"
python3 "$ROOT_DIR/tests/test_panel_put.py"
python3 "$ROOT_DIR/tests/test_panel_can.py"
