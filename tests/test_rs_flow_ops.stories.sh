#!/usr/bin/env bash
# FEAT-024 T36. The longer, seeded histories use the same isolated caller.
set -euo pipefail
exec bash "$(dirname "$0")/test_rs_flow_ops.sh" --stories "$@"
