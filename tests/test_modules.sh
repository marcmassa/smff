#!/usr/bin/env bash
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_modules.py"
python3 "$ROOT_DIR/tests/test_modules_policy.py"
python3 "$ROOT_DIR/tests/test_modules_missing.py"
python3 "$ROOT_DIR/tests/test_modules_selectors.py"
python3 "$ROOT_DIR/tests/test_modules_install.py"
python3 "$ROOT_DIR/tests/test_modules_update.py"
python3 "$ROOT_DIR/tests/test_modules_core.py"
python3 "$ROOT_DIR/tests/test_modules_texts.py"
