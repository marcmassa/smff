#!/bin/bash
# Others use these functions. A hook runs this in each turn: it starts no process that bash can do without.
set +o posix -uo pipefail

# The digest of what it reads, in `sum`.
tool=(shasum -a 256)
if command -v sha256sum >/dev/null; then
    tool=(sha256sum)
elif command -v openssl >/dev/null; then
    tool=(openssl dgst -sha256 -r)
fi
sum_up() {
    local line
    line=$("${tool[@]}")
    sum=${line%% *}
    [[ $sum =~ ^[0-9a-f]{64}$ ]]
}

sha256() { sum_up && echo "$sum"; }

refuse() { printf 'No program was run: %s\n' "$1${help:-}" >&2; exit 2; }

find_store() {
    store=${SMFF_PROGRAMS:-${XDG_DATA_HOME:-${HOME:-}/.local/share}/smff/programs}
    store=${store%/}
    [[ $store = /* ]] || refuse "the store needs an absolute path"
    # The environment changes MACHTYPE.
    target=${BASH_VERSINFO[5]/#arm64/aarch64}
    target=${target/-*linux*/-linux}
    target=${target/-*darwin*/-darwin}
}

# Each folder of a path and its links.
walk() {
    local to at="$1"
    while [ -n "$at" ]; do
        [ ! "$at" -ef "$root" ] || refuse "$store is inside $root"
        folders+=("$at")
        if [ -L "$at" ]; then
            to=$(readlink "$at")
            [[ $to = /* ]] || to=${at%/*}/$to
            walk "$to"
        fi
        at=${at%/*}
    done
}

# The ACLs of macOS, which the mode does not show, and `+` after the last. BASH_REMATCH has one that lets others in.
allows=$'[^\n]*\n( [^\n]*\n)* [0-9]+: [^\n]* allow [^\n]*'
acls() { { [[ $target != *darwin ]] || /bin/ls -ldeH "$@" 2>/dev/null; } && echo +; }
closed() { [[ ! $1 =~ $allows && $'\n'$1 = *$'\n+' ]]; }

# The store and the folders above, and the other files that are given.
check_store() {
    local bad real root="$1" folders=(/)
    [[ -d $store && ! -L $store ]] && real=$(cd "$store" && pwd -P) || refuse "$store is not a folder"
    walk "$store"
    exec 4< <(acls "${folders[@]}" "${@:2}")
    bad=$(find -H "${folders[@]}" -prune \( ! -user 0 ! -user "$EUID" -o \( -perm -20 -o -perm -2 \) ! -perm -1000 \
        -o -samefile "$real" \( ! -user "$EUID" -o ! -perm 700 ! -perm 2700 \) \)) && [ -z "$bad" ] &&
        { closed "$(< /dev/fd/4)" || ! bad=${BASH_REMATCH-}; } ||
        refuse "others can use or change ${bad:-$store}. It needs mode 700, below folders only you can write"
    exec 4<&-
    store=$real
}

there() { [ -e "$1" ] || [ -L "$1" ]; }
own() { [[ -f $1 && ! -L $1 && -O $1 ]]; }
own_file() { own "$1" && { closed "$(acls "$1")" || ! echo "${BASH_REMATCH-}" >&2; }; }

# Run the program that the project asks for.
launch() {
    root=$1 built= platform= binary=
    shift
    { IFS= read -r source_id; read -r uncommitted; } 2>/dev/null < "$root/.agents/program/source"
    [[ ${source_id:-} =~ ^[0-9a-f]{64}$ ]] || refuse ".agents/program/source has no source digest. In a checkout of SMFF, build it: ./rs/build.sh"
    find_store
    receipt=$store/$source_id.$target
    [[ ! -f $receipt || -L $receipt ]] || read -rd '' built platform binary < "$receipt"
    look=("$root")
    [[ -z $binary || ! -e $store/$binary ]] || look+=("$receipt" "$store/$binary")
    ! there "$store" || check_store "${look[@]}"
    where="In your SMFF checkout"
    [ -z "${uncommitted:-}" ] ||
        where="Its source had no commit when it was installed. Only that checkout can build it: ./rs/build.sh
After its commit"
    help="
$where:
./rs/build.sh $source_id"

    program=$store/$binary
    there "$receipt" || refuse "this version is not built here"
    [ "$built $platform" = "$source_id $target" ] && [[ $binary =~ ^[0-9a-f]{64}$ && -O $receipt ]] ||
        refuse "delete $receipt, which is not its receipt"
    there "$program" || refuse "$program is missing"
    # Only after the look at the store.
    own "$program" && sum_up < "$program" || refuse "cannot trust or read $program"
    [ "$sum" = "$binary" ] && [ -x "$program" ] || refuse "delete $program, which was changed"
    shopt -s execfail
    exec "$program" "$@"
    refuse "$program does not run on this computer"
}

[ "${BASH_SOURCE[0]}" != "$0" ] || launch "$@"
