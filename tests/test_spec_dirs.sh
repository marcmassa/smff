#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR/tests"
python3 -m unittest test_spec_dirs test_spec_dir_gates test_spec_dir_links test_spec_dir_scope
