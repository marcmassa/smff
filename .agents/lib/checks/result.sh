# ── Summary ─────────────────────────────────────────
section "Result"
if [ "$EXIT_CODE" -eq 0 ]; then
	echo "  ${C_GREEN}✅ All checks passed — environment ready${C_RESET}"
else
	echo "  ${C_RED}❌ Some checks failed — resolve before continuing${C_RESET}"
fi
if [ -n "${PROOF:-}" ]; then
	[ -z "${SMFF_ZONES:-}" ] || FULL="" # only some suites ran
	PROOF=$(proof end "$PROOF" "$EXIT_CODE" $FULL)
	[ -z "$PROOF" ] || (warn "this run does not count as a proof: $PROOF") || true
fi
echo ""

# The event, for the modules that listen; never changes the result.
if command -v python3 >/dev/null 2>&1; then
	python3 "$ROOT_DIR/.agents/lib/optional.py" --report insight emit "checks finished" \
		--root "$ROOT_DIR" --check-exit "$EXIT_CODE" --check-secs "$SECONDS" \
		--prop "mode=${quality_mode/all/full}" --prop "fresh=${FRESH:+true}" \
		--count-log "${HARNESS_CHECK_LOG:-}" >/dev/null 2>&1 || true
fi

# The results of the tests, for the activity log. --quiet, which keeps the output in a file, does not say it.
if [ -n "${CHECK_STARTED:-}" ]; then
	reports_said=$(python3 "$ROOT_DIR/.agents/lib/optional.py" --report insight test_reports \
		--root "$ROOT_DIR" --since "$CHECK_STARTED" 2>/dev/null) || reports_said=""
	if [ -n "$reports_said" ] && [ -z "${HARNESS_CHECK_LOG:-}" ]; then
		(info "$reports_said") 2>/dev/null || true # apart: a reader that has gone must not end check.sh
	fi
fi
