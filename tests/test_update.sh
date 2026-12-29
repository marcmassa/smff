#!/usr/bin/env bash
# The updates of a project. The ones that render from beginning to end are in test_update_render.sh.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
for name in update update_safe update_journal update_turn update_removal update_modules update_manifest update_notes update_arrivals update_retired update_render_safe; do
    python3 "$ROOT_DIR/tests/test_$name.py"
done
