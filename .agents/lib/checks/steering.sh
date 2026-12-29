# ── Steering Validation ────────────────────────
section "Steering Validation"
if [ -f ".agents/agentic.json" ]; then
    python3 /dev/stdin <<'PYEOF'
import json, os, re, sys
with open('.agents/agentic.json') as f:
    m = json.load(f)
steering = m.get('steering', [])
errors = []
warnings = []
for s in steering:
    fpath = s.get('file', '')
    name = s.get('name', '?')
    if not os.path.isfile(fpath):
        errors.append(f"steering '{name}': file '{fpath}' not found")
    else:
        with open(fpath) as sf:
            content = sf.read()
        for unfinished in ("<!-- TODO", "<!-- smff:write"):
            if unfinished in content:
                errors.append(f"steering '{name}': file '{fpath}' still contains '{unfinished}'")
        if re.search(r'^\s*(?:\d+\.|-)\s*\{[^{}]+\}\s*$', content, re.M):
            errors.append(f"steering '{name}': file '{fpath}' still has an unfilled {{placeholder}} line")
        if not content.startswith('---'):
            warnings.append(f"steering '{name}': missing YAML frontmatter (---)")
        else:
            parts = content.split('---')
            if len(parts) >= 3:
                fm = parts[1]
                if 'name:' not in fm:
                    warnings.append(f"steering '{name}': frontmatter missing 'name'")
                if 'description:' not in fm:
                    warnings.append(f"steering '{name}': frontmatter missing 'description'")
if os.path.isdir('steering'):
    declared = {s['file'] for s in steering}
    # Shipped scaffolds are examples until /init promotes or removes them.
    scaffolds = {s.get('file') for s in m.get('_template_steering_examples', []) if isinstance(s, dict)}
    sys.path.insert(0, '.agents/lib')
    try:
        import pending
        new = pending.is_new('.')
    except (ImportError, ValueError):
        new = False
    for f in os.listdir('steering'):
        fpath = f"steering/{f}"
        if fpath in declared or not f.endswith('.md'):
            continue
        example = fpath in scaffolds
        if example and new and os.path.isfile(fpath):
            with open(fpath, errors='replace') as sf:
                example = re.search('<!-- (TODO|smff:write)', sf.read())
        if not example:  # one that somebody wrote: no agent is told of it
            warnings.append(f"file '{fpath}' in steering/ not declared in agentic.json#steering[]")
for e in errors:
    print(f"[ERROR] {e}")
for w in warnings:
    print(f"[WARN]  {w}")
if errors:
    print(f"[FAIL]    Steering validation: {len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1)
if not steering:
    print("[OK]    No steering files registered (idle)")
else:
    print(f"[OK]    {len(steering)} steering file(s) valid")
PYEOF

    if [ $? -eq 0 ]; then
        pass "Steering validation completed"
    else
        fail "Steering validation found errors"
    fi
else
    warn ".agents/agentic.json not found — skipping steering validation"
fi
