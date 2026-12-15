# ── Progress files check ──────────────────────────
section "Progress Files"
for f in progress/current.md progress/progress.md progress/backlog.md progress/decisions.md progress/handoff.md; do
	if [ -f "$f" ]; then
		pass "Exists $f"
	else
		warn "Missing $f"
	fi
done
