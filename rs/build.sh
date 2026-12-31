#!/bin/bash
# Run in an SMFF checkout. Only this script installs programs.
set -euo pipefail
umask 077
unset CDPATH
cd "$(dirname "$0")/.."
root="$(pwd -P)"
source rs/source.sh
refuse() { printf 'No program was built: %s\n' "$1" >&2; exit 2; }

if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && ! [[ "$1" =~ ^[0-9a-f]{64}$|^--pack(=.*)?$ ]]; }; then
    echo "Usage: ./rs/build.sh [source-digest] | --pack[=<target>,...]" >&2
    exit 2
fi
wanted="${1:-}"
sha256 < /dev/null > /dev/null || refuse "it needs a tool that works out a SHA-256: sha256sum, openssl or shasum"

# To pack: the targets that were asked for, and how Rust calls each one. Only those where the program was run before.
names=() triples=()
if [[ "$wanted" = --pack* ]]; then
    find_store
    asked="$target"
    [[ "$wanted" != *=* ]] || asked="${wanted#*=}"
    wanted=
    offered=
    while read -r name _ || [ -n "$name" ]; do
        [[ "$name" = '' || "$name" = '#'* ]] || offered="$offered $name"
    done < rs/targets.txt
    while IFS= read -r -d , one; do
        found=
        while read -r name triple _ || [ -n "$name" ]; do
            if [[ "$name" = "$one" && "$name" != '#'* && -n "$name" ]]; then found="$triple"; fi
        done < rs/targets.txt
        [ -n "$found" ] || refuse "the program was not run yet on $(printf %q "$one"). It is offered for:$offered"
        names+=("$one")
        triples+=("$found")
    done <<< "$asked,"
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/smff-build.XXXXXX")"
stage=
cleanup() {
    rm -rf "$work"
    if [ -n "$stage" ]; then rm -rf "$stage"; fi
}
trap cleanup EXIT
work="$(cd "$work" && pwd -P)"
# Neither remapped path may introduce another encoded Cargo flag.
[[ "$work" != *[[:cntrl:]]* ]] || refuse "the build folder has a control character. Set TMPDIR to another folder"
mkdir "$work/src" "$work/home" "$work/cargo" "$work/cargo/registry"

# Copy only the files in the digest, from the folder where this is called. A checkout can already have a large rs/target.
copy_folder() {
    local path
    source_files > "$work/files" || refuse "its source cannot be listed"
    while IFS= read -r path; do
        mkdir -p "$work/src/$(dirname "$path")"
        cp "$path" "$work/src/$path"
    done < "$work/files"
    source_id="$(source_digest "$work/src")"
}

clean_git() {
    env -i PATH="$PATH" HOME="$work/home" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null git "$@"
}

# An empty repository borrows the objects, so no filter, hook or setting of the checkout runs.
# Its attributes make `git archive` give the bytes of each file as they were committed.
copy_from_history() {
    local head objects shallow format commit commits inputs names unread=
    head="$(clean_git rev-parse --verify -q 'HEAD^{commit}')" || refuse "this checkout has no Git history to look in"
    format="$(clean_git rev-parse --show-object-format)"
    objects="$(cd "$(clean_git rev-parse --git-path objects)" && pwd -P)"
    shallow="$(clean_git rev-parse --git-path shallow)"
    clean_git init -q --bare --template= --object-format="$format" "$work/git"
    mkdir -p "$work/git/info" "$work/git/objects/info"
    printf '%s\n' "$objects" > "$work/git/objects/info/alternates"
    echo '* -text -eol -ident -filter -working-tree-encoding -export-ignore -export-subst' > "$work/git/info/attributes"
    if [ -f "$shallow" ]; then cp "$shallow" "$work/git/shallow"; fi

    set -f
    # A file outside rs/ was source only in the versions whose list named it: look at every list there was.
    commits="$(clean_git --git-dir="$work/git" log --full-history --format=%H "$head" -- rs/inputs)" ||
        refuse "Git cannot read the history of this checkout"
    inputs="$(for commit in $commits; do
        clean_git --git-dir="$work/git" cat-file blob "$commit:rs/inputs" 2>/dev/null || true
        echo
    done | sort -u)"
    commits="$(clean_git --git-dir="$work/git" --literal-pathspecs log --full-history --format=%H "$head" -- rs $inputs)" ||
        refuse "Git cannot read the history of this checkout"
    for commit in $commits; do
        names="$(clean_git --git-dir="$work/git" cat-file blob "$commit:rs/inputs" 2>/dev/null)" || {
            [ -z "$(clean_git --git-dir="$work/git" ls-tree "$commit" rs/inputs 2>/dev/null)" ] || unread=1
            continue
        }
        rm -rf "$work/old"
        mkdir "$work/old"
        clean_git --git-dir="$work/git" --literal-pathspecs archive --format=tar "$commit" -- rs $names \
            > "$work/tar" 2>/dev/null || { unread=1; continue; }
        tar -xf "$work/tar" -C "$work/old" 2>/dev/null || continue
        if [ "$(source_digest "$work/old" 2>/dev/null)" = "$wanted" ]; then
            set +f
            cd "$work/old"
            copy_folder
            cd "$root"
            return
        fi
    done
    set +f
    if [ -f "$shallow" ]; then
        refuse "the history of this checkout is cut short and has no source $wanted. Bring the rest: git fetch --unshallow"
    fi
    if [ -n "$unread" ] && ls "$objects"/pack/*.promisor > /dev/null 2>&1; then
        refuse "this checkout was cloned without its old files (--filter), so it cannot look for $wanted. Bring them: git fetch --refetch --no-filter"
    fi
    refuse "the history of this checkout has no source $wanted. It may be newer (git pull), or it had no commit when it was installed"
}

if [ -n "$wanted" ]; then copy_from_history; else copy_folder; fi

# Cargo reads settings in each folder above the one where it runs. The first two are of the source itself.
at="$work/src/rs"
while :; do
    for name in config config.toml; do
        file="$at/.cargo/$name"
        if [ -e "$file" ] || [ -L "$file" ]; then
            case "$at" in
                "$work"/*) refuse "the source has settings of Cargo: ${file#"$work/src/"}" ;;
                *) refuse "Cargo would read $file. Set TMPDIR to a folder that is not below $at" ;;
            esac
        fi
    done
    [ -n "$at" ] || break
    at="${at%/*}"
done

cargo="$(type -P cargo)" && [[ "$cargo" = /* ]] || refuse "it needs Cargo, which is not in PATH. Install Rust: https://rustup.rs"
tools="$(dirname "$cargo")"
rustup="${RUSTUP_HOME:-${HOME:-}/.rustup}"
# Ask from / which Rust this is, and use it directly: rustup would read a toolchain file in a folder above. It is not to
# download one that is missing.
sysroot="$(cd / && env -i PATH="$tools:/usr/bin:/bin" HOME="$work/home" RUSTUP_HOME="$rustup" RUSTUP_AUTO_INSTALL=0 rustc --print sysroot 2>/dev/null)" || sysroot=
[[ "$sysroot" != *[[:cntrl:]]* ]] || refuse "the Rust sysroot has a control character"
tools="$sysroot/bin"
[ -n "$sysroot" ] && [ -x "$tools/cargo" ] && [ -x "$tools/rustc" ] ||
    refuse "rustc does not say where a whole Rust is. With rustup: rustup default stable"
# The program keeps some paths of its code, and of the standard library when its source is installed: none is of the person.
paths="--remap-path-prefix=$work=/smff"$'\x1f'"--remap-path-prefix=$sysroot=/rust"

# Cargo does not look again at a crate that it downloaded before: give it a copy of each one of Cargo.lock that has the
# checksum written there. It unpacks them in the temporary folder.
crates="${CARGO_HOME:-${HOME:-}/.cargo}/registry"
if [ -d "$crates/index" ]; then ln -s "$(cd "$crates/index" && pwd -P)" "$work/cargo/registry/index"; fi
[ -f "$work/src/rs/Cargo.lock" ] || refuse "the source has no rs/Cargo.lock"
name= version=
while read -r key _ value; do
    value="${value//\"/}"
    case "$key" in
        name) name="$value" ;;
        version) version="$value" ;;
        checksum)
            [[ "$name-$version" != *[!a-zA-Z0-9._+-]* ]] || refuse "Cargo.lock has a crate with a name that is not plain"
            for file in "$crates"/cache/index.crates.io-*/"$name-$version.crate"; do
                [ -f "$file" ] || continue
                folder="$work/cargo/registry/cache/$(basename "$(dirname "$file")")"
                mkdir -p "$folder"
                cp "$file" "$folder"
                [ "$(sha256 < "$folder/$name-$version.crate")" = "$value" ] ||
                    refuse "$file is not the crate that Cargo.lock names: it was changed. Delete it"
            done
            ;;
    esac
done < "$work/src/rs/Cargo.lock"

compile() (
    cd "$work/src/rs"
    # As rustup does, tell macOS where the libraries of Rust are: without them its `rust-objcopy` fails and the program
    # keeps names of folders.
    env -i PATH="$tools:/usr/bin:/bin" HOME="$work/home" TMPDIR="$work" RUSTUP_HOME="$rustup" \
        CARGO_HOME="$work/cargo" SMFF_SOURCE="$source_id" CARGO_ENCODED_RUSTFLAGS="$paths" DYLD_FALLBACK_LIBRARY_PATH="$sysroot/lib" \
        "$tools/cargo" build --release --offline --locked "$@" --target-dir "$work/target" 2> "$work/said"
)

failed() {
    local kept
    cat "$work/said" >&2
    if grep -q -e '--offline' "$work/said" && ! grep -q -e 'because --locked' "$work/said"; then
        kept="$(mktemp -d "${TMPDIR:-/tmp}/smff-crates.XXXXXX")"
        cp -R "$work/src/." "$kept"
        echo "A crate is not on this computer. Download those of this version, then build again:" >&2
        printf 'cargo fetch --locked --manifest-path=%q\n' "$kept/rs/Cargo.toml" >&2
        echo "This build takes crates only from crates.io. If your Cargo settings put a mirror in its place, it cannot be built here yet." >&2
    fi
    refuse "Cargo failed"
}

# A file for each target, with the whole order that takes it. Nothing is put in the store, and nothing is sent.
pack() {
    local index name triple file made place="$root/rs/target/pack" given="$paths"
    mkdir "$work/pack"
    for ((index = 0; index < ${#names[@]}; index++)); do
        name="${names[$index]}"
        triple="${triples[$index]}"
        [ -d "$sysroot/lib/rustlib/$triple/lib" ] || refuse "this Rust has no libraries for $name. Bring them: rustup target add $triple"
        paths="$given"
        # A program for Linux has no library of the system, so any Linux runs it, and the linker is that of Rust.
        case "$triple" in *-linux-musl) paths="$given"$'\x1f'"-Clinker=rust-lld" ;; esac
        compile --target "$triple" || failed
        file="$work/pack/smff-${source_id:0:12}-$name"
        cat "$work/target/$triple/release/smff" > "$file"
        [ -z "$(find "$file" -size +16777216c)" ] || refuse "the program for $name has more than 16 MB, and nobody could take it"
        if [ "$name" = "$target" ]; then
            chmod 700 "$file"
            [ "$("$file" --version)" = "smff $source_id" ] || refuse "the program does not answer with its source digest"
            chmod 600 "$file"
        fi
    done
    mkdir -p "$place"
    echo "Each file goes to who needs it, and its order too, by a way that they trust. Nothing was sent."
    echo "They put the file in the folder of their project, and run the order there."
    for ((index = 0; index < ${#names[@]}; index++)); do
        name="${names[$index]}"
        file="smff-${source_id:0:12}-$name"
        made="$(sha256 < "$work/pack/$file")"
        cp "$work/pack/$file" "$place/.$file.$$"
        [ "$(sha256 < "$place/.$file.$$")" = "$made" ] || refuse "its copy in $place is not whole"
        mv -f "$place/.$file.$$" "$place/$file"
        printf '\n%s\n./.agents/bootstrap.sh program --take=%s --source=%s --target=%s --digest=%s\n' \
            "$place/$file" "$file" "$source_id" "$name" "$made"
    done
}

if [ "${#names[@]}" -gt 0 ]; then
    pack
    exit 0
fi

find_store
mkdir -p "$store"
check_store "$root"
compile || failed
if grep -q '^warning' "$work/said"; then cat "$work/said" >&2; fi

# A program that is not whole never has permission to run. `ln` never writes over one that is there.
stage="$(mktemp -d "$store/.build.XXXXXX")"
cat "$work/target/release/smff" > "$stage/smff"
binary="$(sha256 < "$stage/smff")"
[ "$binary" = "$(sha256 < "$work/target/release/smff")" ] || refuse "its copy in $store is not whole"
chmod 500 "$stage/smff"
program="$store/$binary"
ln "$stage/smff" "$program" 2>/dev/null || true
if ! there "$program"; then
    refuse "it could not be put in $store. Its disk needs hard links"
fi
if ! own_file "$program" || [ "$(sha256 < "$program")" != "$binary" ] || [ ! -x "$program" ]; then
    refuse "$program was changed. Delete it and build again"
fi

# Publish the receipt only after the installed executable answers.
[ "$("$program" --version)" = "smff $source_id" ] || refuse "$program does not answer with its source digest"
printf '%s\n' "$source_id" "$target" "$binary" > "$stage/receipt"
mv -f "$stage/receipt" "$store/$source_id.$target"
if [ -z "$wanted" ]; then
    printf '%s\n' "$source_id" > .agents/program/source
    # An edit since the copy is newer than this, and `program` says so.
    touch -r "$work/files" .agents/program/source
    if [ -x "$work/target/release/old-programs" ]; then
        "$work/target/release/old-programs" "$store" "$target" "$stage" || echo 'Skipped cleanup of old programs.' >&2
    fi
fi
echo "Built smff $source_id"
