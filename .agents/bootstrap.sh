#!/bin/bash
# The entry of each command: it finds the program, which serves them all (`help`). Only `program --take`, for who has no program, is shell.

# With POSIXLY_CORRECT in the environment, Bash 3.2 does not even read `< <(`.
set +o posix
set -uo pipefail
# Inside a person's session: a word or another exit code could change how it works. Nor do its children hold the output.
[ "${1:-}" != on-agent ] || exec >/dev/null 2>&1

# A hook runs in each turn of a session: `on-agent` starts no process that bash can do without. A name can end with a line break.
[[ "${BASH_SOURCE[0]}" = */* ]] && here="${BASH_SOURCE[0]%/*}/.." || here=..
if [ -n "${ROOT_DIR:-}" ]; then
    ROOT_DIR="$(CDPATH= cd -- "$ROOT_DIR" && pwd && echo .)" && ROOT_DIR="${ROOT_DIR%??}"
elif [ "${1:-}" = on-agent ]; then
    CDPATH= cd -- "$here" || exit 0
    ROOT_DIR="$PWD"
else
    ROOT_DIR="$(CDPATH= cd -- "$here" && pwd && echo .)" && ROOT_DIR="${ROOT_DIR%??}"
fi
[ -n "$ROOT_DIR" ] || { echo "No program was run: the folder of the project cannot be read" >&2; [ "${1:-}" != on-agent ] || exit 0; exit 2; }

# An update that began and did not end, by its journal, which stays in `cut`.
update_cut() {
    local journal space='[[:space:]]*'
    for journal in "$ROOT_DIR"/.harness/backups/*/journal.json; do
        [[ ! "$journal" =~ \.restored-[0-9]+/journal\.json$ && -f "$journal" && -r "$journal" ]] || continue
        cut="$(< "$journal")"
        [[ ! "$cut" =~ \"state\"$space:$space\"started\" ]] || return 0
    done
    return 1
}

# An update leaves a launcher that was already there as a conflict, and a cut one leaves half. Only the files of the
# inventory are used, but in a checkout of SMFF, which has the crate `smff` and no inventory. The launcher cannot look at
# itself, so this does not ask it for the digest. In a cut update they can be ahead of the inventory: its
# journal names them, and the program refuses all but what can work then (D10: an order can be stopped).
run_program() {
    # An order to take a program has only these four, in any order. It does not use what the project asks for.
    local name sum sums cut inventory= space='[[:space:]]*' order= ran=run needed=".agents/program/run.sh .agents/program/source"
    [[ ! "${1:-}" =~ ^--(take|source|target|digest)(=|$) ]] || {
        order=1 ran=taken needed=".agents/program/run.sh .agents/lib/bootstrap-program.sh"
    }
    local source="$ROOT_DIR/.agents/program/source" installed="$ROOT_DIR/.harness/installed.json"
    if [ "${1:-}" = on-agent ]; then
        [[ -f "$source" && -f "$ROOT_DIR/.agents/program/run.sh" && ( ! -e "$installed" || -f "$installed" ) ]] || exit 0
    fi
    if [ -e "$installed" ] || [ ! -e "$ROOT_DIR/rs/smff/Cargo.toml" ]; then
        sums="$({ cd "$ROOT_DIR" && if command -v sha256sum >/dev/null; then sha256sum $needed; elif command -v openssl >/dev/null; then
            openssl dgst -sha256 -r $needed; else shasum -a 256 $needed; fi; } 2>/dev/null)"
        [ ! -r "$installed" ] || inventory="$(< "$installed")"
        for name in $needed; do
            [[ $'\n'"$sums" =~ $'\n'([0-9a-f]{64})\ [\ *]"$name" ]] && sum="${BASH_REMATCH[1]}" || sum=
            [[ "$sum" =~ ^[0-9a-f]{64}$ ]] || [ ! -r "$ROOT_DIR/$name" ] || {
                echo "No program was $ran: the SHA-256 of $name cannot be worked out (sha256sum, openssl or shasum)" >&2
                exit 2
            }
            [[ -n "$sum" && "$inventory" =~ \""$name"\"$space:$space\{[^{}]*\"sha256\"$space:$space\"$sum\" ]] ||
                { [ -n "$sum" ] && update_cut && [[ "$cut" =~ \"(after|before)\"$space:$space\"$sum\"[^{}]*\"path\"$space:$space\""$name"\" ]]; } || {
                order=update-plan
                ! update_cut || order=update-restore
                echo "No program was $ran: $name is not the one that SMFF installed. In your SMFF checkout: ./.agents/bootstrap.sh $order $(printf %q "$ROOT_DIR")" >&2
                exit 2
            }
        done
    elif [ -z "$order" ] && [ "${1:-}" != on-agent ] && [ -e "$source" ] && ! (cd "$ROOT_DIR" && . rs/source.sh && names=$(source_files) && [ -z "$(find $names -newer "$source")" ]); then
        echo "The source of this checkout changed after its last build, and this is the program of before. Build it: ./rs/build.sh" >&2
    fi
    if [ -n "$order" ]; then
        source "$ROOT_DIR/.agents/lib/bootstrap-program.sh" && take_program "$@"
        echo "No program was taken: .agents/lib/bootstrap-program.sh is missing or broken. In your SMFF checkout, run update-plan <project>" >&2
        exit 2
    fi
    . "$ROOT_DIR/.agents/program/run.sh" && launch "$ROOT_DIR" "$@"
    echo "No program was run: .agents/program/run.sh is missing or broken. In your SMFF checkout: ./.agents/bootstrap.sh update-plan <project>" >&2
    exit 2
}

# A run of the checks that failed leaves no pass, also when no program can write its end. Never through a link.
revoke() {
    local common
    common="$(unset ${!GIT_@}; git -C "$1" rev-parse --path-format=absolute --git-common-dir)" || return
    [[ "$common" != /* || -L "$common/smff" ]] || rm -f -- "$common/smff/checks.json"
}

# What the launcher refuses ends in these traps. The program takes the place of this shell, and its number: a signal reaches it.
straight=
[ "${1:-}" != program ] || { straight=1; shift; }
case "${1:-}" in
    on-edit)
        hook= reply=
        for word in "$@"; do
            [[ ${#word} -le 3 || --reply-json != "${word%%=*}"* ]] || hook=1 reply='{}'
            [[ ${#word} -le 3 || --hook-input != "${word%%=*}"* ]] || hook=1
        done
        trap '[ -z "$reply" ] || echo "$reply"; [ -z "$hook" ] || exit 0; exit 1' EXIT
        ;;
    on-run-end) trap 'exit 0' EXIT ;;
    proof-run) [[ "${2:-}" != end || "${5:-}" = 0 ]] || trap 'revoke "${3:-$ROOT_DIR}"' EXIT ;;
esac
[ -z "$straight" ] || run_program "$@"
case "${1:-help}" in
    on-agent)
        shift
        export SMFF_HOOK_PARENT="$PPID"
        { : <&0; } && [ ! -t 0 ] || exec </dev/null
        exec 3<&0
        # The program has its own limit. What hangs all the same is stopped before the CLI has to do it. It has a group of its own, so
        # its end reaches all that it started, and never the group of the CLI nor the terminal.
        {
            read -r pid
            trap 'kill -KILL -- "-$pid"' HUP INT TERM
            read -r -t 2 || kill -KILL -- "-$pid"
        } < <(
            set -m
            { run_program on-agent "$@" --root "$ROOT_DIR" <&3 3<&- >/dev/null 2>&4 4>&- & } 4>&2 2>/dev/null  # what Bash 3.2 can say of the group
            set +m
            echo $!
            wait
            echo
        )
        exit 0
        ;;
    proof-run|check-turn|check-worker) run_program "$@" ;;  # they name the project in their own way
    room)
        for word in "${@:2}"; do
            case "$word" in --root|--root=*) run_program "$@" ;; esac
        done
        run_program room --root "$ROOT_DIR" "${@:2}" ;;
    spec-digest|workflow-digest)
        shift
        [[ "${1:-}" = -* ]] || set -- --spec-dir "$@"
        run_program spec-digest --root "$ROOT_DIR" "$@"
        ;;
    *) run_program "${1:-help}" --root "$ROOT_DIR" "${@:2}" ;;
esac
