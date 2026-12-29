#!/usr/bin/env bash
# docs/changes.md against the program that it is given (R7, R11, R13, R14): its size, its options, the words that it quotes, and its
# commands, run as they are written. test_changes_state.sh calls it.
set -euo pipefail
program=$1
page=docs/changes.md
fail() { echo "[FAIL] $page: $1" >&2; exit 1; }

[ "$(wc -c <"$page")" -le 8000 ] || fail "over 8,000 bytes"

# The same options as the help of the command.
options() { grep -oE -- '--(diff|file|line|with|save|say|by|solve|ask|change)\b' | sort -u; }
diff <(options <"$page") <("$program" changes --root . --none 2>&1 | options) || fail "its options are not those of the command"

# What it says that a person sees, the code writes. A backslash at the end of a line of Rust joins it with the next one.
source=$(cat rs/changes/src/*.rs .agents/program/run.sh)
rows=$(sed -n '/^| You see /,/^$/p' "$page" | sed -n 's/^| `\([^`]*\)`.*/\1/p')
[ "$(wc -l <<<"$rows")" -ge 11 ] || fail "the table of what is seen was not read"
while IFS= read -r words; do
	[[ "$source" = *"$words"* ]] || fail "nothing prints: $words"
done <<<"$rows
none, its last commit is in 
It can enter all the same
it is not what was shown
so nothing was saved
this version is not built here
A save in 
was cut
To go on:
another Git works in
of no change that is here
It is in "

# Its commands, in their order, in a project where a change waits.
place=$(mktemp -d "$TMPDIR/page.XXXXXX")
trap 'rm -rf "$place"' EXIT
shop=$place/shop
export HOME="$place"
printf '%s\n' '[user]' 'name = Eva' 'email = e@example.com' >"$HOME/.gitconfig"
git init -q -b main "$shop"
echo one >"$shop/a.txt"
git -C "$shop" add a.txt
git -C "$shop" commit -q -m start
git -C "$shop" switch -q -c feat/total
echo two >"$shop/a.txt"
tree='' remark='' ran=0
while IFS= read -r line; do
	line=${line//.\/.agents\/bootstrap.sh changes/\"\$program\" changes --root \"\$shop\"}
	line=${line//<name>/total} line=${line//<path>/a.txt} line=${line//<number>/1} line=${line//<tree>/$tree} line=${line//<remark>/$remark}
	said=$(eval "$line") || fail "this does not work: $line"
	case "$line" in
		*--save=*) [[ "$said" = 'Saved: 1 file, in the commit '* ]] || fail "$said" ;;
		*--say*) remark=$(sed -n 's/^Said: the remark \([0-9a-f]*\) .*/\1/p' <<<"$said") ;;
		*--diff*) tree=${tree:-$(sed -n 's/.*--save=//p' <<<"$said")} ;;
		*--solve=*) [[ "$said" = 'Solved: '* ]] || fail "$said" ;;
	esac
	ran=$((ran + 1))
done < <(sed -n '/^```sh/,/^```$/p' "$page" | grep 'bootstrap.sh changes')
[ "$ran" -eq 9 ] || fail "$ran commands ran, not 9"
[ "$(git -C "$shop" log -1 --format=%s)" = '<message>' ] || fail "the save made no commit"

# Whoever lets a branch in looks first, and only where the module is.
for text in .agents/commands/fix.md .agents/commands/done.md docs/factory.md; do
	grep -q 'If `docs/changes.md` exists, .*' "$text" && grep -q 'bootstrap.sh changes <\|bootstrap.sh changes fix/' "$text" ||
		fail "$text does not send there"
done
grep -q '`docs/changes.md`' README.md || fail "README.md does not name it"
echo "The page of changes: 9 commands ran."
