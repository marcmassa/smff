#!/usr/bin/env bash
# An update with `--render`, also when it changes the modules. The rest of the updates is in test_update.sh.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
for name in update_render update_modules_render; do
    python3 "$ROOT_DIR/tests/test_$name.py"
done
