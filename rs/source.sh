#!/bin/bash
# The files of the source of the program, and their digest. Only a checkout of SMFF has them: a project has the digest written.
set -uo pipefail
. .agents/program/run.sh

# Check, then sort by line.
source_files() (
    export LC_ALL=C
    bad() { echo "Not a plain source path: $1" >&2; exit 1; }
    set -- rs
    while IFS= read -r path || [ -n "$path" ]; do
        case "/$path/" in *[!a-zA-Z0-9._/-]*|/-*|*/../*|*/./*|*//*) bad "$path" ;; esac
        set -- "$@" "$path"
    done < rs/inputs || exit 1
    find "$@" \( -path rs/target -o -name .DS_Store \) -prune -o ! -type d -print0 |
        while IFS= read -r -d '' path; do
            [[ $path != *[!a-zA-Z0-9._/-]* && -f $path && ! -L $path ]] || bad "$path"
            echo "$path"
        done | sort -u
)

source_digest() (
    cd "$1" || exit 1
    source_files | while IFS= read -r path; do
        hash=$(sha256 < "$path") || exit 1
        echo "$path $hash"
    done | sha256
)

[ "${BASH_SOURCE[0]}" = "$0" ] || return 0
source_digest .
