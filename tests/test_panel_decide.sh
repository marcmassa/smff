#!/usr/bin/env bash
# What a person decides from the panel: approving a spec, starting its feature and verifying a commit; on the server and on the page.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_panel_decide.py"
python3 "$ROOT_DIR/tests/test_panel_tip.py"
python3 "$ROOT_DIR/tests/test_panel_approving.py"
python3 "$ROOT_DIR/tests/test_panel_verifying.py"
python3 "$ROOT_DIR/tests/test_panel_asked.py"
python3 "$ROOT_DIR/tests/test_panel_recorded.py"
python3 "$ROOT_DIR/tests/test_panel_ordered.py"
