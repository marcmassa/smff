# Sourced after isolated.sh by the suites that are written for bun: bun_tests NAME.test.js... runs those of tests/bun/.
# The 5 s that bun gives by default are not enough with four lanes at once.
bun_tests() {
	command -v bun >/dev/null || { echo "bun is not on this machine: these tests need it (https://bun.sh)" >&2; exit 2; }
	(cd "$ROOT_DIR" && bun test --timeout 60000 "${@/#/./tests/bun/}")
}
# The same, each file in a process of its own and four at once: for tests that wait for one command after another. What each one says comes
# whole, when it ends.
bun_beside() {
	command -v bun >/dev/null || { echo "bun is not on this machine: these tests need it (https://bun.sh)" >&2; exit 2; }
	(cd "$ROOT_DIR" && printf '%s\n' "$@" | xargs -P 4 -I '{}' bash -c 'said=$(bun test --timeout 60000 "./tests/bun/$1" 2>&1); code=$?; printf "%s\n" "$said"; exit $((code != 0))' - '{}')
}
