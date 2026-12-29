#!/usr/bin/env bash
set -euo pipefail
# The program that serves `on-agent` is built for it, before isolated.sh changes HOME (real_program.py).
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_telemetry.py"
python3 "$ROOT_DIR/tests/test_events.py"
python3 "$ROOT_DIR/tests/test_activity.py"
python3 "$ROOT_DIR/tests/test_activity_file.py"
python3 "$ROOT_DIR/tests/test_activity_format.py"
python3 "$ROOT_DIR/tests/test_agent_events.py"
python3 "$ROOT_DIR/tests/test_activity_reports.py"
python3 "$ROOT_DIR/tests/test_activity_reports_safe.py"
python3 "$ROOT_DIR/tests/test_activity_reports_check.py"
python3 "$ROOT_DIR/tests/test_agent_turns.py"
python3 "$ROOT_DIR/tests/test_reports.py"
python3 "$ROOT_DIR/tests/test_report_answers.py"
