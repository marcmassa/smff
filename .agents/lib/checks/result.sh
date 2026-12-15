# ── Summary ─────────────────────────────────────────
section "Result"
if [ "$EXIT_CODE" -eq 0 ]; then
	echo "  ${C_GREEN}✅ All checks passed — environment ready${C_RESET}"
else
	echo "  ${C_RED}❌ Some checks failed — resolve before continuing${C_RESET}"
fi
echo ""

# Opt-in flow telemetry (docs/telemetry.md); never changes the result.
if command -v python3 >/dev/null 2>&1 && [ -f "$ROOT_DIR/.agents/lib/telemetry.py" ]; then
	python3 "$ROOT_DIR/.agents/lib/telemetry.py" emit "checks finished" --root "$ROOT_DIR" --check-exit "$EXIT_CODE" \
		--check-secs "$SECONDS" --prop "mode=${quality_mode/all/full}" --prop "fresh=${FRESH:+true}" \
		--count-log "${HARNESS_CHECK_LOG:-}" >/dev/null 2>&1 || true
fi
