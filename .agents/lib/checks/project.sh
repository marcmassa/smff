# Project checks are implemented separately to keep this gateway navigable.
section "Project Checks"
quality_mode=all
$PY_ONLY && quality_mode=py
$TS_ONLY && quality_mode=ts
$GO_ONLY && quality_mode=go
$SPEC_ONLY && quality_mode=spec
python3 "$ROOT_DIR/.agents/lib/quality.py" --root "$ROOT_DIR" --mode "$quality_mode" $FRESH $FULL ${LOG_DIR:+--log-dir "$LOG_DIR"} \
	${CHECK_GROUP:+--group "$CHECK_GROUP"}
if [ $? -ne 0 ]; then
    fail "Mandatory project checks failed"
fi
if [ -n "$CHECK_GROUP" ]; then
    warn "partial run: only group $CHECK_GROUP and what it needs; it delivers nothing, ./check.sh does"
    exit "$EXIT_CODE"  # also with a check.sh of before, which would go on to the other sections
fi
