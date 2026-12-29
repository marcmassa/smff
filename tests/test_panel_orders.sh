#!/usr/bin/env bash
# The orders in the panel: what the server begins, stops and says of them, and their page. No real agent CLI is started.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_panel_orders.py"
python3 "$ROOT_DIR/tests/test_panel_order_page.py"
python3 "$ROOT_DIR/tests/test_panel_order_drafts.py"
