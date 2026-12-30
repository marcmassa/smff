#!/usr/bin/env bash
# The commands and the files that the documents name are there, and nothing private is published.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT_DIR/tests/bun.sh"
bun_tests docs.test.js
