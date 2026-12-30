# Sourced after isolated.sh by the suites that are written for bun: bun_tests NAME.test.js... runs those of tests/bun/.
bun_tests() {
	command -v bun >/dev/null || { echo "bun is not on this machine: these tests need it (https://bun.sh)" >&2; exit 2; }
	(cd "$ROOT_DIR" && bun test "${@/#/./tests/bun/}")
}
