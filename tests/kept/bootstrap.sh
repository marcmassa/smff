#!/bin/bash
# SMFF command dispatcher. See .agents/lib/help.txt for usage.

set -uo pipefail

if [ -n "${ROOT_DIR:-}" ]; then
    ROOT_DIR="$(cd "$ROOT_DIR" && pwd)"
else
    ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
fi
RENDERER="$ROOT_DIR/.agents/adapters/_common/render.py"
ADAPTERS_DIR="$ROOT_DIR/.agents/adapters"

BOOTSTRAP_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")/lib" && pwd)"
source "$BOOTSTRAP_LIB/bootstrap-common.sh"
source "$BOOTSTRAP_LIB/bootstrap-extensions.sh"
source "$BOOTSTRAP_LIB/bootstrap-lifecycle.sh"
source "$BOOTSTRAP_LIB/bootstrap-configuration.sh"
source "$BOOTSTRAP_LIB/bootstrap-content.sh"
source "$BOOTSTRAP_LIB/bootstrap-render.sh"

# An update leaves a launcher that was already there as a conflict, and a cut one leaves half. In an installation, only
# the files of its inventory are used. The launcher cannot look at itself, so this does not ask it for the digest.
run_program() {
    # An order to take a program has only these four, in any order. It does not use what the project asks for.
    local name sum order= ran=run needed=".agents/program/run.sh .agents/program/source"
    [[ ! "${1:-}" =~ ^--(take|source|target|digest)(=|$) ]] || {
        order=1 ran=taken needed=".agents/program/run.sh .agents/lib/bootstrap-program.sh"
    }
    local source="$ROOT_DIR/.agents/program/source" installed="$ROOT_DIR/.harness/installed.json"
    if [ -e "$installed" ] || [ ! -e "$ROOT_DIR/rs/build.sh" ]; then
        for name in $needed; do
            sum="$({ if command -v sha256sum >/dev/null; then sha256sum; elif command -v openssl >/dev/null; then openssl dgst -sha256 -r
                else shasum -a 256; fi; } 2>/dev/null < "$ROOT_DIR/$name")"
            sum="${sum%% *}"
            [[ "$sum" =~ ^[0-9a-f]{64}$ ]] || [ ! -r "$ROOT_DIR/$name" ] || {
                echo "No program was $ran: the SHA-256 of $name cannot be worked out (sha256sum, openssl or shasum)" >&2
                exit 2
            }
            tr -d '[:space:]' 2>/dev/null < "$installed" |
                grep -E "\"\\$name\":\{[^{}]*\"sha256\":\"$sum\"" >/dev/null || {
                echo "No program was $ran: $name is not the one that SMFF installed. In your SMFF checkout, look at it with ./.agents/bootstrap.sh update-plan <project>" >&2
                exit 2
            }
        done
    elif [ -z "$order" ] && [ -e "$source" ] && ! (cd "$ROOT_DIR" && . .agents/program/run.sh && names=$(source_files) && [ -z "$(find $names -newer "$source")" ]); then
        echo "The source of this checkout changed after its last build, and this is the program of before. Build it: ./rs/build.sh" >&2
    fi
    if [ -n "$order" ]; then
        source "$ROOT_DIR/.agents/lib/bootstrap-program.sh" && take_program "$@"
        echo "No program was taken: .agents/lib/bootstrap-program.sh is missing or broken. In your SMFF checkout, run update-plan <project>" >&2
        exit 2
    fi
    exec bash "$ROOT_DIR/.agents/program/run.sh" "$ROOT_DIR" "$@"
}

# It needs no Python. If its module is not here, what is below says what to do.
if [ "${1:-}" = program ]; then
    for name in run.sh source; do
        [ ! -e "$ROOT_DIR/.agents/program/$name" ] || run_program "${@:2}"
    done
    command -v python3 >/dev/null || {
        echo "program needs the module 'program', which is not installed: in your SMFF checkout, run update-plan <project>" >&2
        exit 2
    }
fi

case "${1:-help}" in
    --help|-h|help|on-agent|on-run-end) ;;  # the last two run inside a person's session: never an error
    *) python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || {
        echo "SMFF needs Python 3.10 or later, first in PATH; $(command -v python3 || echo python3) is $(python3 --version 2>/dev/null || echo missing)" >&2
        [ "$1" = on-edit ] && exit 0  # after each edit of an agent: said, never an error
        exit 2
    }
        ;;
esac

# A command of a module that is not installed says so before anything else runs. Only a name the catalogue
# holds is asked about, so a core command never is.
if grep -qF -- "\"${1:-help}\"" "$BOOTSTRAP_LIB/../schemas/modules.json" 2>/dev/null; then
    python3 "$BOOTSTRAP_LIB/optional.py" --command "$1" || exit $?
fi

# An unknown manifest or inventory format is refused before any command can change files.
case "${1:-help}" in
    --help|-h|help|version|brief|phase-brief|next-phase|review-brief|review-copy|spec-check|approvals|trace|emit|on-edit|on-agent|on-run-end|digest|report|panel|order|phase-checks|suggest-checks|verify|integrate) ;;
    *) python3 "$BOOTSTRAP_LIB/inventory.py" --root "$ROOT_DIR" --check || exit 1 ;;
esac

case "${1:-help}" in
    version)
        python3 "$BOOTSTRAP_LIB/inventory.py" --root "$ROOT_DIR" --describe
        exit $?
        ;;
    update-plan|update-apply|update-restore|update-keep|update-accept|update-adopt|update-remove)
        operation="${1#update-}"
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh update-$operation <project-dir> [options]" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/update.py" --source "$ROOT_DIR" "$operation" "$@"
        exit $?
        ;;
    pilot-validate)
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh pilot-validate docs/pilots/<pilot-id>.json" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/release.py" --root "$ROOT_DIR" pilot "$1"
        exit $?
        ;;
    release-readiness)
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh release-readiness <version> [--write]" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/release.py" --root "$ROOT_DIR" readiness "$@"
        exit $?
        ;;
    capabilities)
        shift
        python3 "$BOOTSTRAP_LIB/capabilities.py" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    inventory-adopt)
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh inventory-adopt <exported-release-dir>" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/install_record.py" adopt "$ROOT_DIR" "$1"
        exit $?
        ;;
    export)
        shift
        dest=""; bad=0; unset modules
        while [ $# -gt 0 ]; do
            case "$1" in
                --modules) [ $# -gt 1 ] && [ -z "${modules+set}" ] || { bad=1; break; }; modules="$2"; shift ;;
                -*)        bad=1 ;;
                *)         [ -z "$dest" ] || bad=1; dest="$1" ;;
            esac
            shift
        done
        if [ "$bad" -eq 1 ] || [ -z "$dest" ]; then
            echo "Usage: ./.agents/bootstrap.sh export <dest> [--modules <name>[,<name>...] | --modules none]" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/optional.py" --names ${modules+"$modules"} || exit $?
        # Every step works on a copy in a temporary folder. The last one alone writes in the destination.
        work=""; trap '[ -z "$work" ] || rm -rf "$work"' EXIT
        work="$(python3 "$RENDERER" --export-begin "$dest" --root "$ROOT_DIR")" || exit $?
        set -- "$work/project"
        python3 "$RENDERER" --export "$1" --root "$ROOT_DIR" || exit $?
        # Small consumer guides and the shared hook policy accompany the gateway.
        for rel in docs/compatibility.md docs/maintenance.md docs/team-policy.md docs/workflow-contract.md docs/trusted-review.md docs/team-policy/example.json docs/framework-{map,overview,workflow,customization}.md docs/quality-checks.md docs/check-plan.md docs/factory.md docs/telemetry.md docs/context-digest.md docs/panel.md docs/orders.md docs/create.md .githooks/pre-commit .githooks/token_limit.py .githooks/README.md; do
            if [ -f "$ROOT_DIR/$rel" ]; then
                mkdir -p "$1/$(dirname "$rel")" || exit $?
                cp -p "$ROOT_DIR/$rel" "$1/$rel" || exit $?
            fi
        done
        # A project tracks its specs and the program version it requests.
        if [ -f "$1/.gitignore" ]; then
            sed -E '/^!?\/specs\//d; /^\/\.agents\/program\/source$/d' "$1/.gitignore" > "$1/.gitignore.export" || exit $?
            mv "$1/.gitignore.export" "$1/.gitignore" || exit $?
        fi
        # A consumer starts unreviewed: the maintainer's acceptance is never exported. A project without `team` can
        # still have the file, kept as a conflict: it is left out.
        if [ -f "$ROOT_DIR/docs/team-policy/scenarios.json" ] &&
            python3 "$BOOTSTRAP_LIB/optional.py" --names team 2>/dev/null; then
            mkdir -p "$1/docs/team-policy" || exit $?
            python3 "$BOOTSTRAP_LIB/team_policy.py" --sanitize-scenarios \
                "$ROOT_DIR/docs/team-policy/scenarios.json" "$1/docs/team-policy/scenarios.json" || exit $?
        fi
        # Synced skills are machine-local (git-ignored): a release ships only the sync tooling.
        find "$1/.agents/skills" -mindepth 1 -maxdepth 1 ! -name 'README.md' ! -name 'sync-skills.sh' -exec rm -rf {} + 2>/dev/null || true
        # Before the inventory, so that it lists only what this project has. --select changes only a folder with this
        # mark, and takes it away.
        : > "$1/.harness-export" || exit $?
        selected="$(python3 "$BOOTSTRAP_LIB/optional.py" --select "$1" ${modules+"$modules"})" || exit $?
        # An installed copy already passed on its request. Only a checkout hashes source.
        if [ -d "$1/.agents/program" ] && [ ! -f "$ROOT_DIR/.harness/installed.json" ]; then
            bash "$ROOT_DIR/.agents/program/run.sh" --digest "$ROOT_DIR" > "$1/.agents/program/source" || {
                echo "The digest of the source in rs/ cannot be worked out: nothing was exported. If the file named above is not of the source, move it out of rs/" >&2
                exit 1
            }
            # Another clone cannot build a source without a commit. An ignored file counts too: it is in the digest.
            if [ -e "$ROOT_DIR/.git" ] && (cd "$ROOT_DIR" && git status --porcelain --ignored --untracked-files=normal -- rs $(cat rs/inputs)) |
                grep -vE '^!! rs/target/$|[ /]\.DS_Store$' >/dev/null; then
                echo uncommitted >> "$1/.agents/program/source"
            fi
        fi
        # Record what was installed: version, formats, and a baseline digest per owned path.
        python3 "$BOOTSTRAP_LIB/install_record.py" create "$1" >/dev/null || exit $?
        python3 "$RENDERER" --export-install "$1" "$dest" --root "$ROOT_DIR" || exit $?
        [ -z "$selected" ] || printf '%s\n' "$selected"
        exit 0
        ;;
    spec-digest)
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh spec-digest <spec-dir>" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/workflow_cli.py" --root "$ROOT_DIR" digest --spec-dir "$1"
        exit $?
        ;;
    spec-dirs)
        shift
        python3 "$BOOTSTRAP_LIB/spec_migrate.py" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    brief)
        python3 "$BOOTSTRAP_LIB/session_brief.py" --root "$ROOT_DIR"
        exit $?
        ;;
    on-edit|phase-checks|suggest-checks)
        case "$1" in on-edit) action=on-edit ;; phase-checks) action=phase ;; *) action=suggest ;; esac
        shift
        python3 "$BOOTSTRAP_LIB/continuous.py" "$action" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    trace)
        shift
        python3 "$BOOTSTRAP_LIB/trace.py" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    verify|integrate)
        module="$1"
        shift
        python3 "$BOOTSTRAP_LIB/$module.py" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    emit)
        shift
        python3 "$BOOTSTRAP_LIB/optional.py" --report insight emit "$@" --root "$ROOT_DIR"
        exit $?
        ;;
    on-agent)
        shift
        # Inside a person's session: an answer or another exit code could change how it works.
        python3 "$BOOTSTRAP_LIB/optional.py" --report insight agent_events "$@" --root "$ROOT_DIR" >/dev/null 2>&1
        exit 0
        ;;
    on-run-end)
        shift
        python3 "$BOOTSTRAP_LIB/run_end.py" --root "$ROOT_DIR" "$@"
        exit 0
        ;;
    digest)
        shift
        python3 "$BOOTSTRAP_LIB/digest.py" refresh --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    report)
        shift
        python3 "$BOOTSTRAP_LIB/reports.py" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    program)
        run_program "${@:2}"
        ;;
    panel|order|create)
        file="${1/order/orders}"
        shift
        exec python3 "$BOOTSTRAP_LIB/$file.py" --root "$ROOT_DIR" "$@"
        ;;
    spec-check|approvals)
        kind=check; [ "$1" = approvals ] && kind=approvals
        shift
        python3 "$BOOTSTRAP_LIB/spec_check.py" "$kind" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    phase-brief|next-phase|review-brief|review-copy)
        kind="${1%-brief}"; kind="${kind#review-}"; [ "$1" = review-brief ] && kind=review; [ "$1" = next-phase ] && kind=next
        shift
        python3 "$BOOTSTRAP_LIB/work_brief.py" "$kind" --root "$ROOT_DIR" "$@"
        exit $?
        ;;
    archive-log)
        shift
        if [ -z "${1:-}" ]; then
            echo "Usage: ./.agents/bootstrap.sh archive-log progress/<file>.md" >&2
            exit 1
        fi
        python3 "$BOOTSTRAP_LIB/session_brief.py" --root "$ROOT_DIR" --archive "$1"
        exit $?
        ;;
    workflow-*)
        operation="${1#workflow-}"
        shift
        python3 "$BOOTSTRAP_LIB/workflow_cli.py" --root "$ROOT_DIR" "$operation" "$@"
        exit $?
        ;;
    detect)            shift; detect "$@" ;;
    --detect)          detect ;;
    clean)             shift; clean_adapters "$@" ;;
    --list-adapters)   list_adapters ;;
    --list-orphans)    list_orphans ;;
    --list-examples)   list_examples ;;
    init)              shift; init_show "$@"; exit $? ;;
    prune)             prune_orphans ;;
    profile)           shift; profile_run "$@" ;;
    add-agent)         shift; add_agent_run "$@" ;;
    remove-examples)   shift; remove_examples_run "$@" ;;
    add-steering)      shift; add_steering_run "$@" ;;
    remove-steering)   shift; remove_steering_run "$@" ;;
    --list-steering)   list_steering ;;
    add-hook)          shift; add_hook_run "$@" ;;
    remove-hook)       shift; remove_hook_run "$@" ;;
    --list-hooks)      list_hooks ;;
    --all)             shift; render_all "$@" ;;
    --check)
        shift
        if [ $# -eq 0 ]; then
            check_drift
        else
            rc=0
            for cli in "$@"; do
                if ! python3 "$RENDERER" --cli "$cli" --root "$ROOT_DIR" --check; then
                    rc=1
                fi
            done
            exit $rc
        fi
        ;;
    --help|-h|help)    print_help ;;
    *)
        cli="$1"
        shift
        if [ "${1:-}" = "--check" ]; then
            python3 "$RENDERER" --cli "$cli" --root "$ROOT_DIR" --check
            exit $?
        else
            render_one "$cli"
        fi
        ;;
esac
