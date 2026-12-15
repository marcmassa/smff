#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_staged_checks.py"
python3 "$ROOT_DIR/tests/test_worktree_edits.py"
python3 "$ROOT_DIR/tests/test_check_memory.py"
python3 "$ROOT_DIR/tests/test_check_resources.py"
