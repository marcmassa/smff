# ── Adapter consistency (regenerated from .agents/agentic.json) ─────
if [ -x "./.agents/bootstrap.sh" ] || [ -f "./.agents/bootstrap.sh" ]; then
	section "Adapter Consistency"
	adapter_outputs_found=0
	for f in opencode.json GEMINI.md .claude/settings.json; do
		if [ -f "$f" ]; then adapter_outputs_found=$((adapter_outputs_found + 1)); fi
	done
	if [ "$adapter_outputs_found" -eq 0 ]; then
		warn "No CLI adapter generated in repo root."
		echo "       Run ./.agents/bootstrap.sh <opencode|gemini-cli|claude-code> to generate one."
	else
		./.agents/bootstrap.sh --check 2>&1
		if [ $? -eq 0 ]; then
			pass "Generated adapters are in sync with .agents/agentic.json"
		else
			fail "Generated adapter drift detected. Run ./.agents/bootstrap.sh <cli> to refresh."
		fi
	fi
else
	warn "./.agents/bootstrap.sh not found — skipping adapter consistency"
fi

# ── Adapter Hygiene (FEAT-007) ────────────────────
if [ -f ".agents/agentic.json" ]; then
	section "Adapter Hygiene"
	python3 - <<'PYEOF'
import json, os, sys
m = json.load(open('.agents/agentic.json'))
tc = m.get('target_clis') or []
if not tc:
    print("[OK]    target_clis not declared — adapter hygiene is not enforced")
    sys.exit(0)
owned = {
    "opencode": ["opencode.json"],
    "gemini-cli": ["GEMINI.md", ".gemini"],
    "claude-code": ["CLAUDE.md", ".claude"],
    "cursor": [".cursor/rules/harness-sdd.mdc", ".cursor/commands", ".cursor/hooks.json"],
    "codex": [".codex/prompts"],
    "antigravity": [".agents/hooks.json"],
}
declared = set(tc)
stray = [(cli, p) for cli, paths in owned.items() if cli not in declared for p in paths if os.path.exists(p)]
for cli, p in stray:
    print(f"[WARN]  generated adapter '{p}' belongs to '{cli}' which is not in target_clis — run ./.agents/bootstrap.sh clean")
if not stray:
    print("[OK]    no stray generated adapters")
PYEOF
	pass "Adapter hygiene checked"
else
	warn ".agents/agentic.json not found — skipping adapter hygiene"
fi
