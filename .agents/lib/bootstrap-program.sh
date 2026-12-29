# Sourced by .agents/bootstrap.sh for `program --take`; shares its root.
# Put in the store a program that another computer built. Only the order says which one, not the project nor the file.
take_program() {
    local arg at marks receipt program disk asks whole="Copy the order whole, from who gave it to you"
    file= source_id= asked= digest= stage= job= linked= made=()
    . "$ROOT_DIR/.agents/program/run.sh"
    refuse() { printf 'No program was taken: %s\n' "$1" >&2; exit 2; }
    for arg in "$@"; do
        case "$arg" in
            --take=?*) file="${arg#*=}" ;;
            --source=?*) source_id="${arg#*=}" ;;
            --target=?*) asked="${arg#*=}" ;;
            --digest=?*) digest="${arg#*=}" ;;
            *) refuse "$(printf %q "$arg") is not of this order. $whole" ;;
        esac
    done
    [ "$#" -eq 4 ] && [ -n "$file" ] && [ -n "$asked" ] && [[ "$source_id $digest" =~ ^[0-9a-f]{64}\ [0-9a-f]{64}$ ]] ||
        refuse "the order needs --take, --target, and --source and --digest with 64 digits, once each. $whole"
    find_store
    disk="cannot write in $store. Look at its permissions and its disk"
    [ "$asked" = "$target" ] ||
        refuse "this computer is $target, and the order is for $(printf %q "$asked"). Ask for the file and the order for $target"
    [[ "$file" = /* ]] || file="./$file"
    there "$file" || refuse "there is no file $file. Write its place in --take"
    [ -f "$file" ] && [ -r "$file" ] && [ ! -L "$file" ] || refuse "$file is not a plain file that you can read. Give the file itself"

    # If it is not taken, all that this makes goes away, also the folders above.
    at="$store"
    while [ -n "$at" ] && ! there "$at"; do made+=("$at"); at="${at%/*}"; done
    trap undo_take EXIT
    trap 'exit 130' HUP INT TERM
    umask 077
    # Another take that is refused can take away the folder that both found missing: then it is made again.
    for at in 1 2 3; do
        mkdir -p "$store" 2>/dev/null || refuse "$disk"
        check_store "$ROOT_DIR"
        stage="$(mktemp -d "$store/.take.XXXXXX" 2>/dev/null)" && break
    done
    [ -n "$stage" ] || refuse "$disk"

    # The file can change: only its copy counts.
    within 60 copy_taken || refuse "$file was not read in 60 seconds. Copy it to this computer"
    [ "$code" -eq 0 ] || refuse "$file changed or could not be copied to $store. Look at the disk, and try again"
    [ -z "$(find "$stage/smff" -size +16777216c)" ] || refuse "$file has more than 16 MB. Ask for it again"
    found="$(sha256 < "$stage/smff")" || refuse "no SHA-256 can be worked out. Install sha256sum, openssl or shasum"
    [ "$found" = "$digest" ] ||
        refuse "$file has the digest $found, and the order says $digest. It is another, or was cut or changed. Ask for both again"
    if [[ "$target" = *darwin ]]; then
        marks="$(/bin/ls -ld@ "$file")" || refuse "$file is gone"
        [[ "$marks" != *$'\t'com.apple.quarantine$'\t'* ]] || refuse "$file has the mark of a download, and macOS runs none that has it.
It is that of the order. If you trust who gave you the order, take the mark away and give the order again:
xattr -d com.apple.quarantine $(printf %q "$file")"
    fi

    chmod 500 "$stage/smff" || refuse "$disk"
    within 5 ask_taken || refuse "the program did not end in 5 seconds. Tell who gave it to you"
    if [ "$code" -ne 0 ] && ! runs_here; then
        refuse "$store is on a disk that runs no program (noexec). Set SMFF_PROGRAMS to a folder of another disk"
    fi
    [ "$code" -eq 0 ] || refuse "the program does not start or fails (exit $code) here. Tell who gave it to you"
    found="$(tr -d '\0' < "$stage/said")"
    # By its digest: a variable of bash has no NUL, and $() takes away the ends of line.
    [ "$(sha256 < "$stage/said")" = "$(printf 'smff %s\n' "$source_id" | sha256)" ] ||
        refuse "the program answers $(printf %q "$found"), and the order says the source $source_id. Ask for both again"

    # As build.sh does: `ln` never writes over one that is there, and the receipt is last.
    program="$store/$digest"
    receipt="$store/$source_id.$target"
    ! there "$receipt" || own_file "$receipt" || refuse "$receipt is not a plain file of yours. Delete it, and give the order again"
    printf '%s\n' "$source_id" "$target" "$digest" > "$stage/receipt" || refuse "$disk"
    trap '' HUP INT TERM
    if ! there "$program"; then
        if ln "$stage/smff" "$program" 2>/dev/null; then
            linked="$program"
        else  # another take can have put it meanwhile
            there "$program" || refuse "it could not be put in $store. Its disk needs hard links"
        fi
    fi
    own_file "$program" && [ "$(sha256 < "$program")" = "$digest" ] && [ -x "$program" ] ||
        refuse "$program was changed. Delete it, and give the order again"
    mv -f "$stage/receipt" "$receipt" 2>/dev/null || refuse "$disk"
    linked=
    # Another take that had put it, and was refused, can have taken it away before this receipt named it.
    there "$program" || ln "$stage/smff" "$program" 2>/dev/null || refuse "$program was taken away. Give the order again"
    # What a take that was killed left. Of a day, for another one can be at work.
    find "$store" -maxdepth 1 -type d -name '.take.*' -user "$EUID" -mtime +0 -exec rm -rf {} + 2>/dev/null
    echo "Taken: smff $source_id. The file is not needed any more."
    asks=
    [ ! -e "$ROOT_DIR/.harness/installed.json" ] || read -r asks 2>/dev/null < "$ROOT_DIR/.agents/program/source"
    [[ ! "$asks" =~ ^[0-9a-f]{64}$ || "$asks" = "$source_id" ]] || echo "This project still asks for another version, $asks.
Update it to the version of this program. If it is not to change, ask for the file and the order of that one."
    exit 0
}

undo_take() {
    [ -z "$job" ] || kill -KILL -- "-$job" 2>/dev/null
    # A receipt of another take can name the program that this one put, also just when it is deleted.
    if [ -n "$linked" ] && ! named; then
        rm -f "$linked"
        ! named || ln "$stage/smff" "$linked" 2>/dev/null
    fi
    [ -z "$stage" ] || rm -rf "$stage"
    [ "${#made[@]}" -eq 0 ] || rmdir "${made[@]}" 2>/dev/null
}

named() { grep -D skip -qsx "$digest" "$store"/*.*; }

# Whether the disk of the store lets a program run, whatever that of the order is.
runs_here() {
    printf '#!/bin/bash\n' > "$stage/try" && chmod 500 "$stage/try" && "$stage/try"
} 2>/dev/null

# What was opened has the inode of the file: it is not where a link, put there meanwhile, goes.
copy_taken() {
    exec 3< "$file" && one="$(ls -di "$file")" && two="$(ls -Ldi /dev/fd/3)" &&
        [ "${one%% *}" = "${two%% *}" ] && head -c 16777217 <&3 > "$stage/smff"
} 2>/dev/null

ask_taken() {
    (exec -c "$stage/smff" --version < /dev/null) | head -c 200 > "$stage/said"
} 2>/dev/null

# Run a function in a group of its own, which is killed whole when it ends or its seconds do. `code` is its exit code.
within() {
    local late= began=$SECONDS
    set -m
    # Bash 3.2 can say "child setpgid: Operation not permitted" here, and the group is right all the same.
    { "$2" 2>&4 4>&- & } 4>&2 2>/dev/null
    job=$!
    set +m
    while kill -0 "$job" 2>/dev/null; do
        [ $((SECONDS - began)) -le "$1" ] || { late=1; break; }
        sleep 0.1
    done
    kill -KILL -- "-$job" 2>/dev/null
    wait "$job" 2>/dev/null
    code=$?
    job=
    [ -z "$late" ]
}
