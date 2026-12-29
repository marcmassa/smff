# Sourced by .agents/bootstrap.sh; shares its root and adapter context.
add_agent_run() {
    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi

    local yes_flag=""
    local name=""
    local mode=""
    while [ "${1:-}" != "" ]; do
        case "$1" in
            --yes|-y) yes_flag="1" ;;
            --all-matched|--matched) mode="all-matched" ;;
            -*)
                echo "ERROR: unknown add-agent option: $1" >&2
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

    if [ "$mode" = "all-matched" ]; then
        local matched
        matched=$(python3 "$RENDERER" --profile --root "$ROOT_DIR" 2>&1 | python3 -I -c "
import json, sys
data = sys.stdin.read()
start = data.find('{')
r = json.loads(data[start:])
print('\n'.join(e['name'] for e in r['examples_matching']))
")
        if [ -z "$matched" ]; then
            echo "No template examples match this project. Nothing to add."
            return 0
        fi
        echo "Promoting all template examples that match this project:"
        echo "$matched" | sed 's/^/  - /'
        echo ""
        local confirm="n"
        if [ -n "$yes_flag" ]; then
            confirm="y"
        elif [ -t 0 ]; then
            printf "Proceed? [y/N]: "
            read -r confirm
        fi
        case "$confirm" in
            y|Y|yes|YES)
                python3 "$RENDERER" --add-agent "$(printf '%s\n' "$matched" | paste -sd, -)" --root "$ROOT_DIR" || return 1
                echo ""
                echo "Re-rendering adapters for all CLIs..."
                ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
                ;;
            *)
                echo "Aborted. No changes made."
                return 0
                ;;
        esac
        return 0
    fi

    if [ -z "$name" ]; then
        echo "Usage: ./.agents/bootstrap.sh add-agent <name> [--yes] | --all-matched [--yes]" >&2
        echo ""
        echo "Available template examples:"
        list_examples | sed 's/^/  - /'
        return 1
    fi

    local confirm="n"
    if [ -n "$yes_flag" ]; then
        confirm="y"
    elif [ -t 0 ]; then
        printf "Promote '%s' from _template_subagents_examples to subagents[]? [y/N]: " "$name"
        read -r confirm
    fi
    case "$confirm" in
        y|Y|yes|YES)
            python3 "$RENDERER" --add-agent "$name" --root "$ROOT_DIR" || return 1
            echo ""
            echo "Re-rendering adapters for all CLIs..."
            ROOT_DIR="$ROOT_DIR" "$ROOT_DIR/.agents/bootstrap.sh" --all --yes >/dev/null
            ;;
        *)
            echo "Aborted. No changes made."
            ;;
    esac
}

detect() {
    if [ "${1:-}" = "--clis" ]; then
        detect_clis
        return 0
    fi
    echo "Detecting CLIs and project stack..."
    echo ""
    echo "Available adapters:"
    list_adapters
    echo ""
    echo "Project stack:"
    if [ -x "$RENDERER" ] || [ -f "$RENDERER" ]; then
        python3 "$RENDERER" --detect-stack --root "$ROOT_DIR"
    else
        echo "(project stack detection unavailable: $RENDERER not found)"
    fi
}

detect_clis() {
    ROOT_DIR="$ROOT_DIR" python3 -I - $(codex_hooks) <<'PYEOF'
import json, os, sys
root = os.environ.get("ROOT_DIR", os.getcwd())
owned = {
    "opencode": ["opencode.json"],
    "gemini-cli": ["GEMINI.md", ".gemini"],
    "claude-code": ["CLAUDE.md", ".claude"],
    "cursor": [".cursor/rules/harness-sdd.mdc", ".cursor/commands", ".cursor/hooks.json"],
    "codex": [".codex/prompts"] + sys.argv[1:],
    "antigravity": [".agents/hooks.json"],
}
out = {}
for name, paths in owned.items():
    existing = [p for p in paths if os.path.exists(os.path.join(root, p))]
    out[name] = {"generated_paths": existing, "state": "present" if existing else "absent"}
out["host_hints"] = {
    var: ("set" if os.environ.get(var) else "unset")
    for var in ("CLAUDECODE", "CURSOR_TRACE_ID")
}
print(json.dumps(out, indent=2))
PYEOF
}

get_target_clis() {
    python3 -I -c "
import json, sys
m = json.load(open(sys.argv[1]))
tc = m.get('target_clis')
print('\n'.join(tc) if isinstance(tc, list) else '')
" "$ROOT_DIR/.agents/agentic.json" 2>/dev/null
}

set_target_clis() {
    python3 -I - "$ROOT_DIR" "$@" <<'PYEOF'
import json, sys
root, names = sys.argv[1], [a for a in sys.argv[2:] if a]
path = root + "/.agents/agentic.json"
m = json.load(open(path))
m["target_clis"] = names
with open(path, "w") as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write("\n")
PYEOF
}

clean_adapters() {
    local all_flag=""
    local keep=()
    while [ $# -gt 0 ]; do
        case "$1" in
            --all) all_flag="1" ;;
            -*) echo "ERROR: unknown clean option: $1" >&2; return 1 ;;
            *) keep+=("$1") ;;
        esac
        shift
    done

    if [ -n "$all_flag" ]; then
        :
    elif [ ${#keep[@]} -gt 0 ]; then
        :
    else
        # shellcheck disable=SC2207
        keep=($(get_target_clis))
        if [ ${#keep[@]} -eq 0 ]; then
            echo "ERROR: no target_clis declared in .agents/agentic.json and no CLI arguments given." >&2
            echo "Usage: ./.agents/bootstrap.sh clean [cli...] | clean --all" >&2
            return 1
        fi
    fi

    if [ ! -f "$RENDERER" ]; then
        echo "ERROR: Renderer not found at $RENDERER" >&2
        return 1
    fi
    # What a CLI owns is in its record and in its renderer: no list here (render_record.py).
    python3 "$RENDERER" --root "$ROOT_DIR" --clean ${keep[@]+"${keep[@]}"}
}

