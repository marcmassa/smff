# Flags:
#   --quiet      Print only warnings, failures, and the result (only the failing sections on failure);
#                the form agents should use, to keep session context small
#   --verbose    Show full command output instead of tail-only
#   --py-only    Skip non-Python sections
#   --ts-only    Skip non-TypeScript sections
#   --go-only    Skip non-Go sections
#   --spec-only  Run only spec/infrastructure validations (fast CI gate for spec PRs)
#   --fresh      Run every project check, ignoring what passed before with unchanged inputs
#   --no-color   Disable ANSI colors
#
# Note: this script intentionally uses `set -uo pipefail` (NOT `-e`) so that
# individual `fail()` calls can decide whether to set the exit code. The exit
# code is finalized at the end based on the accumulated $EXIT_CODE.

VERBOSE=false
PY_ONLY=false
TS_ONLY=false
GO_ONLY=false
SPEC_ONLY=false
FRESH=""
USE_COLOR=true
QUIET=false
EXIT_CODE=0

for arg in "$@"; do
	case "$arg" in
		--verbose)   VERBOSE=true ;;
		--py-only)   PY_ONLY=true ;;
		--ts-only)   TS_ONLY=true ;;
		--go-only)   GO_ONLY=true ;;
		--spec-only) SPEC_ONLY=true ;;
		--fresh) FRESH=--fresh ;;
		--no-color)  USE_COLOR=false ;;
		--quiet)     QUIET=true ;;
		*) echo "check.sh: unknown option: $arg (see the usage at the top of check.sh)" >&2; exit 2 ;;
	esac
done

if $QUIET; then
	# Same checks, same exit code; only the passing detail is withheld.
	passthrough=()
	for arg in "$@"; do
		[ "$arg" = "--quiet" ] || passthrough+=("$arg")
	done
	check_log=$(mktemp "${TMPDIR:-/tmp}/check-log.XXXXXX") || exit 2
	trap 'rm -f -- "$check_log"' EXIT
	HARNESS_CHECK_LOG="$check_log" "$ROOT_DIR/check.sh" --no-color ${passthrough[@]+"${passthrough[@]}"} >"$check_log" 2>&1
	code=$?
	if [ "$code" -eq 0 ]; then
		grep -E '\[(WARN|FAIL|ERROR)\]' "$check_log" || true
		echo "check.sh: PASS ($(grep -c '\[PASS\]' "$check_log") checks passed)"
	elif grep -Eq '\[(FAIL|ERROR)\]' "$check_log"; then
		# First pass records failing section numbers. The second prints them in order.
		awk '
			FNR == 1 { section = 0; rule = 0 }
			/^━+$/ { rule = !rule; if (rule) section++ }
			NR == FNR { if (/\[(FAIL|ERROR)\]|❌|DRIFT/) bad[section] = 1; next }
			(section in bad) || /\[WARN\]/ { print }
		' "$check_log" "$check_log"
		echo "check.sh: FAIL (run ./check.sh for the full output)"
	else
		cat "$check_log"
	fi
	exit "$code"
fi

if ! $USE_COLOR || [ ! -t 1 ]; then
	C_RESET=""; C_BOLD=""; C_RED=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""
else
	C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'; C_RED=$'\033[31m'; C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_BLUE=$'\033[34m'
fi

section() {
	echo ""
	echo "${C_BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${C_RESET}"
	echo "${C_BOLD}  $1${C_RESET}"
	echo "${C_BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${C_RESET}"
}

pass() { echo "  ${C_GREEN}[PASS] $1${C_RESET}"; }
fail() { echo "  ${C_RED}[FAIL] $1${C_RESET}"; EXIT_CODE=1; }
warn() { echo "  ${C_YELLOW}[WARN] $1${C_RESET}"; }
info() { echo "  ${C_BLUE}[INFO] $1${C_RESET}"; }

run_or_tail() {
	if $VERBOSE; then
		"$@"
	else
		"$@" 2>&1 | tail -10
	fi
}
