#!/usr/bin/env bash
# What `changes` lists, how one change is, and the rules that the Python has too. The looking itself is in test_changes.sh.
#     test_changes_state.sh [list|one|said|killed|remarks|planted|save|between|next|lost|ways|team|rules|module|texts [Class.test ...]]    all of it, or one part
set -euo pipefail
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export BASE_REGISTRY="${BASE_REGISTRY:-${CARGO_HOME:-$HOME/.cargo}/registry}"
. "$(dirname "$0")/isolated.sh"
cd "$(dirname "$0")/.."
part() {
	if [ "$1" = texts ]; then
		PYTHONPATH=tests python3 -B -c 'import test_changes_support; print(test_changes_support.build().parents[1] / "smff")' >"$TMPDIR/program" &&
			bash tests/changes_texts.sh "$(cat "$TMPDIR/program")"
		return
	fi
	python3 -B tests/test_rs_base_limit.py python3 -B "tests/test_changes_$1.py" "${@:2}"
}
if [ $# -gt 0 ]; then
	part "$@"
	exit
fi
PYTHONPATH=tests python3 -B -c 'import test_changes_support; test_changes_support.build()' # one build for all
part list &
list=$!
failed=0
part one || failed=1
part said || failed=1
part killed || failed=1
part remarks || failed=1
part planted || failed=1
part save || failed=1
part between || failed=1
part next || failed=1
part lost || failed=1
part ways || failed=1
part team || failed=1
part rules || failed=1
part module || failed=1
part texts || failed=1
wait "$list" || failed=1
exit "$failed"
