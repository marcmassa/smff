#!/usr/bin/env bash
# Release build in a private store, separate from the test binary.
exec bash "$(dirname "$0")/test_rs_gates.sh" --program
