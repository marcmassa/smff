# A setting whose module is not installed fails here: what it asks for would not run.
if modules_output=$(python3 "$ROOT_DIR/.agents/lib/optional.py" --configured 2>&1); then
	pass "Every setting that needs a module has it installed"
else
	fail "${modules_output#\[FAIL\] }"
fi
# Unlike a module that is absent, one in part is seldom meant. Nothing needs it, or the line above fails.
while IFS= read -r modules_partial; do
	warn "$modules_partial"
done < <(python3 "$ROOT_DIR/.agents/lib/optional.py" --partial 2>/dev/null)
