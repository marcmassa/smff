#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_digest.py"
python3 "$ROOT_DIR/tests/test_digest_flow.py"
