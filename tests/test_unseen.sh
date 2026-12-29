#!/usr/bin/env bash
# FEAT-024 R4, permission faults require an ordinary user.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
exec python3 -B tests/test_unseen.py "$@"
