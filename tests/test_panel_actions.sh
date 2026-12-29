#!/usr/bin/env bash
# What the panel runs, one confirmation at a time, and what must be true for it to begin.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_panel_actions.py"
python3 "$ROOT_DIR/tests/test_panel_acting.py"
python3 "$ROOT_DIR/tests/test_panel_run.py"
python3 "$ROOT_DIR/tests/test_panel_shown.py"
python3 "$ROOT_DIR/tests/test_panel_open.py"
python3 "$ROOT_DIR/tests/test_panel_add.py"
python3 "$ROOT_DIR/tests/test_panel_adding.py"
