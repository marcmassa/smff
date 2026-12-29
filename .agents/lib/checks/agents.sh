# ── Sub-Agent check ───────────────────────────────
section "Sub-Agents"
declared_subagents=""
if [ -f ".agents/agentic.json" ]; then
	declared_subagents=$(python3 -I -c "
import json
m = json.load(open('.agents/agentic.json'))
names = []
for sa in m.get('subagents', []) + m.get('_template_subagents_examples', []):
    name = sa.get('name')
    if name:
        names.append(name)
print('\n'.join(names))
")
fi
for dir in .agents/subagents/*/; do
	name=$(basename "$dir")
	if [ -f "${dir}SUBAGENT.md" ]; then
		pass "Subagent $name (SUBAGENT.md)"
	elif printf '%s\n' "$declared_subagents" | grep -qx "$name"; then
		warn "Subagent $name: missing SUBAGENT.md"
	fi
done

if ! ls .agents/subagents/*/SUBAGENT.md &>/dev/null 2>&1; then
	warn "No subagents defined in .agents/subagents/"
fi

# ── SOUL.md check — declared subagents must have SOUL.md ──────────────
if [ -f ".agents/agentic.json" ]; then
python3 -I - <<'PYEOF'
import json, sys, os
root = os.getcwd()
manifest = json.load(open(".agents/agentic.json"))
errors = []
for sa in manifest.get("subagents", []):
    name = sa["name"]
    if name == "agent-template":
        continue
    soul_path_str = sa.get("soul", f".agents/subagents/{name}/SOUL.md")
    soul_path = os.path.join(root, soul_path_str)
    if not os.path.exists(soul_path):
        errors.append(name)
if errors:
    for name in errors:
        print(f"  [FAIL] Subagent '{name}': missing SOUL.md (.agents/subagents/{name}/SOUL.md)")
    sys.exit(1)
else:
    for sa in manifest.get("subagents", []):
        name = sa["name"]
        if name == "agent-template":
            continue
        print(f"  [PASS] Subagent {name} (SOUL.md)")
PYEOF
soul_rc=$?
if [ $soul_rc -ne 0 ]; then
	EXIT_CODE=1
fi
fi

if [ -x "./.agents/bootstrap.sh" ] && [ -f ".agents/agentic.json" ]; then
	section "Subagent Consistency"
	orphans=$(./.agents/bootstrap.sh --list-orphans 2>/dev/null)
	if [ -z "$orphans" ]; then
		pass "No orphaned canonical subagents"
	else
		warn "Canonical subagent(s) on disk but not in .agents/agentic.json:"
		for o in $orphans; do
			echo "       - $o"
		done
		echo "       Run ./.agents/bootstrap.sh prune to clean up, or restore the entry in .agents/agentic.json. A role that you changed stays: move it or delete it yourself."
	fi

	section "Init Validation"
	# The /init completion gate. Detects:
	#   - scaffold metadata leaked into subagents[] (_lifecycle, _intent, category)
	#   - sub-agents missing required fields (name, mode, description, role_file, permission)
	#   - role_file pointing to a non-existent file
	#   - leftover scaffolds (_template_subagents_examples[]) on a non-fresh install
	# This is INFORMATIONAL on first run (init may not have been run yet).
	# Once /init has been run, this MUST be green.
	init_json=$(python3 ./.agents/adapters/_common/render.py --validate-init --root "$PWD" 2>/dev/null)
	init_rc=$?
	if [ $init_rc -eq 0 ] && [ -n "${init_json}" ]; then
		pass "/init completion gate: manifest is shaped correctly"
	else
		init_state=$(echo "${init_json}" | python3 -I -c "import sys, json; print(json.load(sys.stdin).get('state','?'))" 2>/dev/null || echo "?")
		if [ "${init_state}" = "FRESH" ] || [ "${init_state}" = "EMPTY" ]; then
			info "/init has not been run yet (state: ${init_state}). The agent should run /init to shape the manifest."
		else
			fail "/init completion gate: state=${init_state} — the manifest is not correctly shaped. Run /init (or ./.agents/bootstrap.sh init --validate) for details."
			echo "${init_json}" | python3 -I -c "
import sys, json
try:
    d = json.load(sys.stdin)
    for e in d.get('errors', []):
        print(f'       ERROR: {e}')
    for w in d.get('warnings', []):
        print(f'       WARN:  {w}')
except Exception:
    pass
" 2>/dev/null
		fi
	fi

	# A new project is complete when nothing is left to write in it. Until /init has run there is nothing to say.
	case "$init_json" in *'"state": "INITIALIZED"'*)
		if ! init_left=$(python3 ./.agents/lib/pending.py --new 2>&1); then
			fail "This project is not complete: something is left to write in it (./.agents/bootstrap.sh init --pending)"
			printf '%s\n' "$init_left" | sed 's/^/       /'
		fi ;;
	esac
fi
