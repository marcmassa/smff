#!/usr/bin/env bash
# FEAT-024 T36. Regression cases from independent review.
set -euo pipefail
exec bash "$(dirname "$0")/test_rs_flow_ops.sh" --review "$@"
