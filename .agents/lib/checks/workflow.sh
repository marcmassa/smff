# ── Feature list validation ───────────────────────
section "Feature List Validation"
if [ -f "feature_list.json" ]; then
	if python3 -I -c "import json; json.load(open('feature_list.json'))" 2>/dev/null; then
		pass "feature_list.json is valid JSON"
	else
		fail "feature_list.json is NOT valid JSON"
	fi

	python3 /dev/stdin <<'PYEOF'
import json, os, sys
sys.path.insert(0, '.agents/lib')
from spec_paths import gate_spec_dir  # specs/<ID>-<name>, or a legacy specs/<name>
with open('feature_list.json') as f:
    data = json.load(f)

valid_status = {"pending", "spec_ready", "in_progress", "done", "blocked"}
errors = []

for feat in data['features']:
    if feat['status'] not in valid_status:
        errors.append(f"{feat['id']}: invalid status '{feat['status']}'")

# The concurrency limit, including any team override, is enforced by workflow-check.
requires_spec = {"spec_ready", "in_progress", "done"}
for feat in data['features']:
    if feat.get('sdd') and feat['status'] in requires_spec:
        spec_dir = gate_spec_dir('.', feat)
        for fname in ('requirements.md', 'design.md', 'tasks.md'):
            if not os.path.isfile(os.path.join(spec_dir, fname)):
                errors.append(f"{feat['id']}: sdd=true, status={feat['status']}, missing {spec_dir}/{fname}")

if errors:
    for e in errors:
        print(f"[ERROR] {e}")
    sys.exit(1)
else:
    print(f"[OK]    feature_list.json valid ({len(data['features'])} features)")
    in_prog = [f for f in data['features'] if f['status'] == 'in_progress']
    if in_prog:
        print(f"        {len(in_prog)} feature(s) in progress: " + ', '.join(f"{f['id']} — {f['name']}" for f in in_prog))
    else:
        print("        No features in progress")
PYEOF

	if [ $? -eq 0 ]; then
		pass "Feature list validation completed"
	else
		fail "Errors in feature_list.json"
	fi
else
	warn "feature_list.json not found — the workflow contract below decides whether that is allowed"
fi

# Always runs: an active team_policy with missing or malformed state must fail.
section "SDD Workflow Contract"
workflow_output=$(python3 "$ROOT_DIR/.agents/lib/workflow_cli.py" --root "$ROOT_DIR" check 2>&1)
workflow_rc=$?
echo "  $workflow_output"
if [ "$workflow_rc" -eq 0 ]; then
	pass "Workflow state, approvals, and evidence are consistent"
else
	fail "Workflow contract violations block this check"
fi

# Unknown manifest or inventory formats are refused, never guessed at.
if versions_output=$(python3 "$ROOT_DIR/.agents/lib/inventory.py" --root "$ROOT_DIR" --check 2>&1); then
	pass "Manifest and inventory format versions are supported"
else
	echo "  $versions_output"
	fail "Unsupported format version"
fi
