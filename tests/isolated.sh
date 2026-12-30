# Sourced by every suite: it runs again in a home and a temporary folder of its own, away after it. The check locks of the person
# are in the temporary folder, and the store of programs is in the home. The settings in that home are of nobody and break what reads
# them: a test that depends on those of the person fails here, on every computer.
if [ "${SMFF_SUITE_PARENT:-}" != "$PPID" ]; then
	SMFF_TEST_PLACE=$(mktemp -d "${TMPDIR:-/tmp}/smff-suite.XXXXXX") || exit 2
	# What a detached process of the suite still writes can stop the first try.
	trap 'for _ in 1 2 3 4 5 6 7 8; do rm -rf "$SMFF_TEST_PLACE" 2>/dev/null && break; sleep 0.5; done' EXIT
	export SMFF_TEST_PLACE
	mkdir -p "$SMFF_TEST_PLACE/tmp" "$SMFF_TEST_PLACE/home/.config/smff" "$SMFF_TEST_PLACE/home/hooks" || exit 2
	printf '{"version": 1, "projects": ["~/one", "~/two"]}\n' >"$SMFF_TEST_PLACE/home/.config/smff/panel.json"
	printf '#!/bin/sh\necho "a hook in the settings of the person ran" >&2\nexit 1\n' >"$SMFF_TEST_PLACE/home/hooks/pre-commit"
	chmod +x "$SMFF_TEST_PLACE/home/hooks/pre-commit"
	printf '%s\n' '[user]' 'useConfigOnly = true' '[commit]' 'gpgSign = true' '[tag]' 'gpgSign = true' '[gpg]' 'program = false' \
		'[init]' 'defaultBranch = of-the-person' '[core]' "hooksPath = $SMFF_TEST_PLACE/home/hooks" >"$SMFF_TEST_PLACE/home/.gitconfig"
	# A signal interrupts wait, so it is passed on to all the suite, and its files go when nothing of it is left. Under ./check.sh the
	# suite stays in the group that the check measures and stops; alone it has its own.
	stop_suite() {
		trap '' TERM INT HUP
		kill -TERM -- "-$suite" 2>/dev/null || kill -TERM "$suite" 2>/dev/null || :
		for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 -- "-$suite" 2>/dev/null || break; sleep 0.3; done
		kill -KILL -- "-$suite" 2>/dev/null || :
		wait "$suite" || :
		exit "$1"
	}
	[ -n "${HARNESS_CHECK_SESSION:-}" ] || set -m
	env -u XDG_CONFIG_HOME -u XDG_CACHE_HOME -u XDG_DATA_HOME -u SMFF_PROGRAMS -u GIT_CONFIG_GLOBAL GIT_CONFIG_NOSYSTEM=1 HOME="$SMFF_TEST_PLACE/home" TMPDIR="$SMFF_TEST_PLACE/tmp" \
		SMFF_SUITE_PARENT="$$" bash "$0" "$@" <&0 &
	suite=$!
	set +m
	trap 'stop_suite 143' TERM
	trap 'stop_suite 130' INT
	trap 'stop_suite 129' HUP
	wait "$suite"
	exit $?
fi
unset SMFF_SUITE_PARENT
