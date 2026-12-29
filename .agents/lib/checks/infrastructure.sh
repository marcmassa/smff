# ── SDD Infrastructure check ──────────────────────
section "SDD Infrastructure"
if [ -f "DESIGN.md" ]; then
	pass "Exists DESIGN.md (Global Architecture)"
else
	warn "Missing DESIGN.md in root directory"
fi

for f in specs/README.md specs/templates/requirements.md specs/templates/design.md specs/templates/tasks.md; do
	if [ -f "$f" ]; then
		pass "Exists $f"
	else
		warn "Missing $f"
	fi
done

if [ -f ".agents/agentic.json" ]; then
	pass "Exists .agents/agentic.json (canonical manifest)"
	if python3 -I -c "import json; json.load(open('.agents/agentic.json'))" 2>/dev/null; then
		pass ".agents/agentic.json is valid JSON"
	else
		fail ".agents/agentic.json is NOT valid JSON"
	fi
else
	fail "Missing .agents/agentic.json — this is the canonical manifest"
fi

if [ -f ".agents/bootstrap.sh" ]; then
	pass "Exists .agents/bootstrap.sh (adapter renderer)"
else
	warn "Missing .agents/bootstrap.sh"
fi

if [ -f ".agents/BOOTSTRAP.md" ]; then
	pass "Exists .agents/BOOTSTRAP.md (LLM fallback for unknown CLIs)"
else
	warn "Missing .agents/BOOTSTRAP.md"
fi
