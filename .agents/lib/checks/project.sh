# Project checks are implemented separately to keep this gateway navigable.
section "Project Checks"
quality_mode=all
$PY_ONLY && quality_mode=py
$TS_ONLY && quality_mode=ts
$GO_ONLY && quality_mode=go
$SPEC_ONLY && quality_mode=spec
python3 "$ROOT_DIR/.agents/lib/quality.py" --root "$ROOT_DIR" --mode "$quality_mode" $FRESH
if [ $? -ne 0 ]; then
    fail "Mandatory project checks failed"
fi
