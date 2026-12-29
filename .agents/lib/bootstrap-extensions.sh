# Sourced by .agents/bootstrap.sh; shares its root and adapter context.
list_steering() {
    python3 -I -c "
import json, sys
m = json.load(open(sys.argv[1]))
for s in m.get('steering', []):
    print(f'{s[\"name\"]}  file={s[\"file\"]}  applies_to={s.get(\"applies_to\",[\"*\"])}  {s.get(\"description\",\"\")}')
if not m.get('steering'):
    print('(no steering files active)')
" "$ROOT_DIR/.agents/agentic.json"
}

add_steering_run() {
    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi

    local name=""
    local description=""
    local applies_to="*"

    while [ "${1:-}" != "" ]; do
        case "$1" in
            --description) description="$2"; shift ;;
            --applies-to)  applies_to="$2"; shift ;;
            --yes|-y) ;;
            -*)
                echo "ERROR: unknown add-steering option: $1" >&2
                echo "Usage: ./.agents/bootstrap.sh add-steering <name> --description '...' [--applies-to 'agent1,agent2']" >&2
                return 1
                ;;
            *)
                if [ -z "$name" ]; then
                    name="$1"
                else
                    echo "ERROR: unexpected positional argument: $1" >&2
                    return 1
                fi
                ;;
        esac
        shift
    done

    if [ -z "$name" ]; then
        echo "Usage: ./.agents/bootstrap.sh add-steering <name> --description '...' [--applies-to 'agent1,agent2']" >&2
        echo ""
        echo "Current steering files:"
        list_steering | sed 's/^/  /'
        return 1
    fi

    local file="steering/${name}.md"

    # Create steering/ directory if missing
    mkdir -p "$ROOT_DIR/steering"

    # A new steering file is written ready to edit: real frontmatter, no instructions to delete.
    if [ ! -f "$ROOT_DIR/$file" ]; then
        STEERING_NAME="$name" STEERING_DESCRIPTION="$description" STEERING_APPLIES="$applies_to" \
            python3 -I - "$ROOT_DIR/specs/templates/steering.md" "$ROOT_DIR/$file" <<'PY'
import os, sys
template, target = sys.argv[1:3]
fallback = ('---\nname: {name}\ndescription: "{description}"\napplies_to:\n{applies_to}\n---\n\n'
            '# {name}\n\n{description}\n\n## Rules\n\n1. {A concrete rule an agent can follow}\n')
try:
    text = open(template, encoding='utf-8').read()
except OSError:
    text = fallback
if '{name}' not in text or '{applies_to}' not in text:
    text = fallback
roles = [role.strip() for role in os.environ['STEERING_APPLIES'].split(',') if role.strip()] or ['*']
values = {'{name}': os.environ['STEERING_NAME'],
          '{description}': os.environ['STEERING_DESCRIPTION'].replace('"', "'"),
          '{applies_to}': '\n'.join('  - "{}"'.format(role) for role in roles)}
for key, value in values.items():
    text = text.replace(key, value)
open(target, 'w', encoding='utf-8').write(text)
PY
        echo "Created $file"
    else
        echo "Steering file already exists: $file (reusing)"
    fi

    # Add entry to agentic.json, in place of one with the same name. The values are arguments, never code.
    python3 -I - "$ROOT_DIR/.agents/agentic.json" "$name" "$file" "$description" "$applies_to" <<'EOF' || return 1
import json, sys
path, name, file, description, applies_to = sys.argv[1:]
with open(path) as f:
    m = json.load(f)
m['steering'] = [h for h in m.get('steering', []) if h.get('name') != name]
m['steering'].append({'name': name, 'file': file, 'description': description,
                      'applies_to': [a.strip() for a in applies_to.split(',') if a.strip()]})
with open(path, 'w') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write('\n')
print('Added steering entry: ' + name)
EOF

    echo ""
    echo "Re-rendering adapters for all CLIs..."
    ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
    echo "Done."
}

remove_steering_run() {
    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi

    local name="${1:-}"
    if [ -z "$name" ]; then
        echo "Usage: ./.agents/bootstrap.sh remove-steering <name>" >&2
        echo ""
        echo "Current steering files:"
        list_steering | sed 's/^/  /'
        return 1
    fi

    python3 -I - "$ROOT_DIR/.agents/agentic.json" "$name" <<'EOF' || return 1
import json, sys
path, name = sys.argv[1:]
with open(path) as f:
    m = json.load(f)
before = m.get('steering', [])
m['steering'] = [h for h in before if h.get('name') != name]
with open(path, 'w') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write('\n')
if len(before) == len(m['steering']):
    print('Steering entry "{}" not found in agentic.json (no change)'.format(name))
else:
    print('Removed steering entry: {} (file on disk NOT deleted)'.format(name))
EOF

    echo ""
    echo "Re-rendering adapters for all CLIs..."
    ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
    echo "Done."
}

list_hooks() {
    python3 -I -c "
import json, sys
m = json.load(open(sys.argv[1]))
for h in m.get('hooks', []):
    print(f'{h[\"event\"]:<28} script={h[\"script\"]}  on_failure={h.get(\"on_failure\",\"warn\")}  {h.get(\"description\",\"\")}')
if not m.get('hooks'):
    print('(no hooks registered)')
" "$ROOT_DIR/.agents/agentic.json"
}

add_hook_run() {
    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi

    local event=""
    local script=""
    local description=""
    local on_failure="warn"

    while [ "${1:-}" != "" ]; do
        case "$1" in
            --event)        event="$2"; shift ;;
            --script)       script="$2"; shift ;;
            --description)  description="$2"; shift ;;
            --on-failure)   on_failure="$2"; shift ;;
            --yes|-y) ;;
            -*)
                echo "ERROR: unknown add-hook option: $1" >&2
                echo "Usage: ./.agents/bootstrap.sh add-hook --event <event> --script <path> [--description '...'] [--on-failure warn|error|ignore]" >&2
                return 1
                ;;
            *)
                echo "ERROR: unexpected positional argument: $1" >&2
                return 1
                ;;
        esac
        shift
    done

    if [ -z "$event" ] || [ -z "$script" ]; then
        echo "Usage: ./.agents/bootstrap.sh add-hook --event <event> --script <path> [--description '...'] [--on-failure warn|error|ignore]" >&2
        echo ""
        echo "Known events: on_spec_created, on_spec_approved, on_implementation_start, on_implementation_complete, on_review_start, on_review_complete, on_feature_done, on_check_pass, on_code_edit, on_phase_complete, on_run_end"
        echo ""
        echo "Current hooks:"
        list_hooks | sed 's/^/  /'
        return 1
    fi

    # Both are written in a script: the event is a plain name, and the description stays in one line, in its comment.
    if [[ ! "$event" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "ERROR: an event is a name of letters, digits and '_'" >&2
        return 1
    fi
    description="${description//[$'\n\r']/ }"
    if [ -z "$description" ]; then
        description="Hook for event: $event"
    fi

    # Create script if it doesn't exist
    if [ ! -f "$ROOT_DIR/$script" ]; then
        mkdir -p "$(dirname "$ROOT_DIR/$script")"
        cat > "$ROOT_DIR/$script" <<EOF
#!/bin/bash
# Hook: $event — $description
echo "Hook $event triggered"
echo "Feature: \${FEATURE_ID:-\?} — \${FEATURE_NAME:-\?}"
# TODO: customize this hook
EOF
        chmod +x "$ROOT_DIR/$script"
        echo "Created $script (+x)"
    else
        echo "Script already exists: $script (reusing)"
    fi

    # Add entry to agentic.json, in place of one for the same event and script. The values are arguments, never code.
    python3 -I - "$ROOT_DIR/.agents/agentic.json" "$event" "$script" "$description" "$on_failure" <<'EOF' || return 1
import json, sys
path, event, script, description, on_failure = sys.argv[1:]
with open(path) as f:
    m = json.load(f)
m['hooks'] = [h for h in m.get('hooks', []) if (h.get('event'), h.get('script')) != (event, script)]
m['hooks'].append({'event': event, 'script': script, 'description': description, 'on_failure': on_failure})
with open(path, 'w') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write('\n')
print('Added hook: {} -> {}'.format(event, script))
EOF

    echo ""
    echo "Re-rendering adapters for all CLIs..."
    ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
    echo "Done."
}

remove_hook_run() {
    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi

    local event=""
    local script=""

    while [ "${1:-}" != "" ]; do
        case "$1" in
            --event)   event="$2"; shift ;;
            --script)  script="$2"; shift ;;
            --yes|-y)  ;;
            -*)
                echo "ERROR: unknown remove-hook option: $1" >&2
                echo "Usage: ./.agents/bootstrap.sh remove-hook --event <event> --script <path>" >&2
                return 1
                ;;
            *)
                echo "ERROR: unexpected positional argument: $1" >&2
                return 1
                ;;
        esac
        shift
    done

    if [ -z "$event" ] || [ -z "$script" ]; then
        echo "Usage: ./.agents/bootstrap.sh remove-hook --event <event> --script <path>" >&2
        echo ""
        echo "Current hooks:"
        list_hooks | sed 's/^/  /'
        return 1
    fi

    python3 -I - "$ROOT_DIR/.agents/agentic.json" "$event" "$script" <<'EOF' || return 1
import json, sys
path, event, script = sys.argv[1:]
with open(path) as f:
    m = json.load(f)
before = m.get('hooks', [])
m['hooks'] = [h for h in before if (h.get('event'), h.get('script')) != (event, script)]
with open(path, 'w') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write('\n')
if len(before) == len(m['hooks']):
    print('Hook {} -> {} not found in agentic.json (no change)'.format(event, script))
else:
    print('Removed hook: {} -> {} (file on disk NOT deleted)'.format(event, script))
EOF

    echo ""
    echo "Re-rendering adapters for all CLIs..."
    ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
    echo "Done."
}

