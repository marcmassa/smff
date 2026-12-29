#!/usr/bin/env bash
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR/tests"
python3 -m unittest test_proofs_runs test_proofs_work test_proofs_places test_proofs_received
