#!/usr/bin/env bash
# The command `order`, with invented agent CLIs: no real one ever runs. Most of its time is waiting, so its files run side by side.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT_DIR/tests/test_orders_end.py" >"$TMPDIR/end" 2>&1 &
end=$!
python3 "$ROOT_DIR/tests/test_orders_watch.py" >"$TMPDIR/watch" 2>&1 &
watch=$!
failed=0
for name in orders orders_record orders_safe orders_planted orders_one orders_new orders_left orders_spec; do
	python3 "$ROOT_DIR/tests/test_$name.py" || failed=1
done
wait "$end" || failed=1
wait "$watch" || failed=1
cat "$TMPDIR/end" "$TMPDIR/watch"
exit "$failed"
