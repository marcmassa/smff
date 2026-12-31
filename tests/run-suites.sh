#!/usr/bin/env bash
# Runs the framework suites for check.sh, with bounded concurrency. Register a new suite in SUITES.
#   HARNESS_CHECK_PART=2/4 runs the second of four parts, for computers that share the work: together they run every suite.
#   SMFF_ZONES=<commit> runs only what the change since it needs, by tests/zones.txt; with any doubt, every suite. The program that
#   answers is that of the folder SMFF_ZONES_FROM, or of this one.
#   HARNESS_CHECK_SERIAL=1 overrides HARNESS_CHECK_JOBS (default 4,
#   or half the logical CPUs when that is fewer).
set -uo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Long suites start first. Alternate the heavy ones across two macOS and four Linux parts.
SUITES="test_rust_code test_rs_panel test_rs_orders test_rs_going test_rs_talk test_rs_update test_changes_state test_rs_integrate test_rs_story test_rs_create test_rs_checks test_rs_flow_states test_changes test_rs_judge test_rs_flow test_rs_check test_rs_page test_setup test_rs_briefs test_rs_update.answers test_rs_update.undo test_rust_check test_docs test_rs_factory_verify test_token_limit test_zones test_rs_entry test_rs_hooks test_insight test_insight_reports test_insight_digests test_rs_look test_rs_program test_rs_take test_rs_on_agent test_no_python"
registered=$SUITES
if [ -n "${SMFF_ZONES:-}" ]; then
	from=${SMFF_ZONES_FROM:-$ROOT_DIR}
	said=$(bash "$from/.agents/program/run.sh" "$from" zones --root "$ROOT_DIR" "$SMFF_ZONES" 2>&1) || said="all $said"
	unset SMFF_ZONES SMFF_ZONES_FROM
	chosen=$(sed -n '1{/^zones ./!q;};2s/^suites //p' <<<"$said")
	wanted=""
	for t in $chosen; do
		case " $registered " in
			*" $t "*) wanted="$wanted $t" ;;
			*) said="all: $t of tests/zones.txt is no suite"; wanted=""; break ;;
		esac
	done
	if [ -n "$wanted" ]; then
		SUITES=""
		for t in $registered; do
			case "$wanted " in *" $t "*) SUITES="$SUITES$t " ;; esac
		done
	fi
	echo "  ${wanted:+Only }${said%%$'\n'*}"
fi
if [ -n "${HARNESS_CHECK_PART:-}" ]; then
	case "$HARNESS_CHECK_PART" in
		[1-9]/[1-9]) part=${HARNESS_CHECK_PART%/*}; parts=${HARNESS_CHECK_PART#*/} ;;
		*) part=1; parts=0 ;;
	esac
	[ "$part" -le "$parts" ] || { echo "HARNESS_CHECK_PART must be a part and how many there are, as 2/4" >&2; exit 2; }
	# Elsewhere one part would look like a whole check that passed.
	[ "${CI:-}" = true ] || { echo "HARNESS_CHECK_PART is only for CI, where other computers run the other parts" >&2; exit 2; }
	unset HARNESS_CHECK_PART
	turn=0; SUITES=""
	for t in $registered; do
		[ $((turn++ % parts + 1)) -ne "$part" ] || SUITES="$SUITES$t "
	done
	echo "  Part $part of $parts of the suites: $SUITES"
fi

cpus=$(getconf _NPROCESSORS_ONLN 2>/dev/null)
case "$cpus" in ""|0*|*[!0-9]*) cpus=4 ;; esac  # a word here would end Bash 3.2 with exit 0
half=$((cpus / 2))
jobs=${HARNESS_CHECK_JOBS-$((half < 1 ? 1 : half > 4 ? 4 : half))}
if [ "${HARNESS_CHECK_SERIAL:-0}" = "1" ]; then jobs=1; fi
case "$jobs" in
	[1-9]|[12][0-9]|3[0-2]) ;;
	*) echo "HARNESS_CHECK_JOBS must be an integer from 1 to 32" >&2; exit 2 ;;
esac
# What a run that was killed left, once it is two days old.
find "${TMPDIR:-/tmp}/" -maxdepth 1 -type d -user "$(id -u)" \( -name 'smff-suite.??????' -o -name 'smff-logs.??????' \) -mtime +1 \
	-exec chmod -R u+rwx {} \; -exec rm -rf {} \; 2>/dev/null
logs=$(mktemp -d "${TMPDIR:-/tmp}/smff-logs.XXXXXX") || exit 2
trap '[ -n "${kept:-}" ] || rm -rf "$logs"' EXIT
run_suite() {
	local start=$SECONDS rc
	bash "$ROOT_DIR/tests/$1.sh" >"$logs/$1.log" 2>&1
	rc=$?
	echo "$rc" >"$logs/$1.rc"
	echo "  $1 ended with $rc in $((SECONDS - start)) s"  # the results come together at the end
}
exists() { [ -f "$ROOT_DIR/tests/$1.sh" ]; }

# Every lane takes the next suite that nobody took: the shell makes the file only when it is not there, so one of them has it.
run_free() {
	for t in $SUITES; do
		[ ! -e "$logs/$t.taken" ] && exists "$t" && (set -C; : >"$logs/$t.taken") 2>/dev/null && run_suite "$t"
	done
}
if [ "$jobs" -eq 1 ]; then
	run_free
else
	for ((lane=0; lane < jobs; lane++)); do
		run_free &
	done
	wait
fi

status=0
for t in $SUITES; do
	if ! exists "$t"; then
		echo "  [FAIL] Missing required tests/${t}.sh"
		status=1
	elif [ "$(cat "$logs/$t.rc" 2>/dev/null)" = "0" ]; then
		echo "  [PASS] ${t}"
		grep '^SKIPPED: ' "$logs/$t.log" | sort -u | sed 's/^/        /'
	else
		echo "  [FAIL] ${t} (bash tests/${t}.sh to reproduce); whole log: $logs/${t}.log"
		kept=1
		# Of bun, what was expected is said before the name of the test.
		grep -E -B 14 '^(\(fail\)|\[FAIL\]|test .* FAILED|error(\[|:))' "$logs/$t.log" 2>/dev/null | head -n 120 | sed 's/^/        /'
		tail -n 15 "$logs/$t.log" 2>/dev/null | sed 's/^/        /'
		status=1
	fi
done
# A suite on disk that nobody registered would silently never run.
for path in "$ROOT_DIR"/tests/test_*.sh; do
	name=${path##*/}
	name=${name%.sh}
	case "$name" in *[!a-z0-9_]*) continue ;; esac
	case " $registered " in *" $name "*) ;; *) echo "  [FAIL] tests/${name}.sh is not registered in tests/run-suites.sh"; status=1 ;; esac
	grep -q '^\. .*/isolated\.sh"$' "$path" || { echo "  [FAIL] tests/${name}.sh does not source tests/isolated.sh"; status=1; }
done
exit "$status"
