#!/usr/bin/env bash
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_check_plan.py"
python3 "$ROOT_DIR/tests/test_check_plan_runs.py"
python3 "$ROOT_DIR/tests/test_check_plan_page.py"
python3 "$ROOT_DIR/tests/test_check_pace.py"
python3 "$ROOT_DIR/tests/test_check_pace_kept.py"
python3 "$ROOT_DIR/tests/test_check_group.py"
python3 "$ROOT_DIR/tests/test_check_work.py"
# These wait more than they work, so they go together.
running=()
for name in stop interrupted limits; do
	python3 "$ROOT_DIR/tests/test_check_plan_$name.py" &
	running+=($!)
done
status=0
for one in "${running[@]}"; do
	wait "$one" || status=1
done
exit "$status"
