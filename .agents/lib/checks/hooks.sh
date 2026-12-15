# ── Hooks Validation ──────────────────────────
section "Hooks Validation"
python3 /dev/stdin <<'PYEOF'
import json, os, sys
with open('.agents/agentic.json') as f:
    m = json.load(f)
hooks = m.get('hooks', [])
known_events = {
    "on_spec_created", "on_spec_approved",
    "on_implementation_start", "on_implementation_complete",
    "on_review_start", "on_review_complete",
    "on_feature_done", "on_check_pass",
    "on_code_edit", "on_phase_complete", "on_run_end"
}
errors = []
warnings = []

if not os.path.isfile('hooks/run-hooks.sh'):
    errors.append("hooks/run-hooks.sh not found")
elif not os.access('hooks/run-hooks.sh', os.X_OK):
    errors.append("hooks/run-hooks.sh is not executable")

for h in hooks:
    script = h.get('script', '')
    event = h.get('event', '?')
    if not os.path.isfile(script):
        errors.append(f"hook script '{script}' (event={event}) not found")
    elif os.path.getsize(script) == 0:
        errors.append(f"hook script '{script}' (event={event}) is empty")
    elif not os.access(script, os.X_OK):
        errors.append(f"hook script '{script}' (event={event}) is not executable")
    if event not in known_events:
        warnings.append(f"hook event '{event}' is not a standard SDD event (custom?)")

for e in errors:
    print(f"[ERROR] {e}")
for w in warnings:
    print(f"[WARN]  {w}")
if errors:
    sys.exit(1)
if not hooks:
    print("[OK]    No hooks registered (hooks system is idle)")
else:
    print(f"[OK]    {len(hooks)} hook(s) registered, run-hooks.sh present")
PYEOF

if [ $? -eq 0 ]; then
    pass "Hooks validation completed"
else
    fail "Hooks validation found errors"
fi
