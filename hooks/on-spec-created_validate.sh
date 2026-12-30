#!/bin/bash
# Hook: on_spec_created — validate the structure of a newly created spec
set -euo pipefail
ROOT="${ROOT_DIR:-.}"
FEATURE="${FEATURE_NAME:-${FEATURE_ID:-}}"
# specs/<ID>-<name>/, or the legacy specs/<name>/ of an older project.
SPEC_DIR="$ROOT/specs/${FEATURE_ID:-}-${FEATURE_NAME:-}"
[ -d "$SPEC_DIR" ] || SPEC_DIR="$ROOT/specs/$FEATURE"
if [ -z "$FEATURE" ] || [ ! -d "$SPEC_DIR" ]; then
    echo "WARN: spec directory ${SPEC_DIR:-specs/<ID>-<name>} not found"
    exit 0
fi
COUNT=$(find "$SPEC_DIR" -maxdepth 1 -type f -name '*.md' | wc -l | tr -d ' ')
if [ "$COUNT" -ne 3 ]; then
    echo "WARN: expected 3 .md files in $SPEC_DIR, found $COUNT"
fi
if ! grep -q '^### R[0-9]' "$SPEC_DIR/requirements.md" 2>/dev/null; then
    echo "WARN: no EARS requirements (### R<n>) found in $SPEC_DIR/requirements.md"
fi
echo "Spec structure validation complete"
exit 0
