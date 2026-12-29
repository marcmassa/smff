#!/usr/bin/env bash
# FEAT-024. Run the real gates first, then the faults, one at a time.
set -euo pipefail
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")"
exec python3 -B -m unittest twins.mutations "$@"
