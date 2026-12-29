#!/usr/bin/env bash
# The command `create`. No real agent CLI is started.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_create.py"
python3 "$ROOT_DIR/tests/test_create_files.py"
python3 "$ROOT_DIR/tests/test_create_steps.py"
python3 "$ROOT_DIR/tests/test_create_finish.py"
python3 "$ROOT_DIR/tests/test_create_cut.py"
python3 "$ROOT_DIR/tests/test_create_texts.py"
python3 "$ROOT_DIR/tests/test_panel_create.py"
python3 "$ROOT_DIR/tests/test_panel_create_held.py"
python3 "$ROOT_DIR/tests/test_panel_create_page.py"
python3 "$ROOT_DIR/tests/test_panel_create_states.py"
python3 "$ROOT_DIR/tests/test_panel_create_guards.py"
