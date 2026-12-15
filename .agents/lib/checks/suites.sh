# ── CLI Adapter Parity & Placeholders Tests (FEAT-002) ───────
section "CLI Adapter Tests"
if [ -f "$ROOT_DIR/tests/run-suites.sh" ]; then
	bash "$ROOT_DIR/tests/run-suites.sh" || EXIT_CODE=1
else
	# A consumer project may have its own tests/; the suites run only where shipped.
	echo "  [SKIP] framework suites (optional): this project does not carry them"
fi
