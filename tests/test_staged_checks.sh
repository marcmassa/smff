#!/usr/bin/env bash
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_staged_checks.py"
python3 "$ROOT_DIR/tests/test_full_and_affected.py"
python3 "$ROOT_DIR/tests/test_test_stacks.py"
python3 "$ROOT_DIR/tests/test_verify.py"
python3 "$ROOT_DIR/tests/test_verify_pool.py"
python3 "$ROOT_DIR/tests/test_integrate.py"
python3 "$ROOT_DIR/tests/test_worktree_edits.py"
python3 "$ROOT_DIR/tests/test_check_memory.py"
python3 "$ROOT_DIR/tests/test_check_resources.py"
python3 "$ROOT_DIR/tests/test_check_output.py"
