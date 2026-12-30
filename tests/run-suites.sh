#!/usr/bin/env bash
# Runs the framework suites for check.sh, with bounded concurrency. Register a new suite in SUITES.
#   HARNESS_CHECK_PART=2/4 runs the second of four parts, for computers that share the work: together they run every suite.
#   SMFF_ZONES=<commit> runs only what the change since it needs, by tests/zones.txt; with any doubt, every suite. The program that
#   answers is that of the folder SMFF_ZONES_FROM, or of this one.
#   HARNESS_CHECK_SERIAL=1 overrides HARNESS_CHECK_JOBS (default 4,
#   or half the logical CPUs when that is fewer: the share check_resources.py lets a run use).
set -uo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

SUITES="test_cli_adapter_parity test_rust test_rust_code test_rust_kept test_ported test_rs_kernel test_rs_records test_rs_modules test_rs_inventory test_rs_events test_rs_log test_rs_interfaces test_rs_judge test_rs_checks_run test_rs_checks_run.review test_rs_checks_turns test_rs_checks_turns.limits test_rs_checks_stacks test_rs_checks_stacks.review test_rs_checks_quality test_rs_checks_quality.mutations test_rs_checks_edit test_rs_checks_edit.random test_rs_checks_edit.more test_rs_checks_edit.review test_rs_checks_phase test_rs_checks_phase.more test_rs_checks_phase.review test_rs_pace_run test_rs_pace_run.prior test_rs_pace_run.review test_rs_pace_groups test_rs_pace_groups.limits test_rs_pace_groups.review test_rs_pace_plan test_rs_pace_plan.review test_rs_proofs_code test_rs_proofs_code.random test_rs_story.clone test_rs_story.entries test_rs_story.faults test_rs_story.installation test_rs_story.mixed test_rs_story.python-installation test_rs_story.python test_rs_story.revoke test_rs_story test_rs_story.today test_rs_gates test_rs_gates.program test_rs_integrate test_rs_integrate.ends test_rs_integrate.git test_rs_integrate.queue test_rs_integrate.race test_rs_integrate.random test_rs_integrate.review test_rs_integrate.records test_rs_verify_queue test_rs_verify_queue.ends test_rs_verify_queue.place test_rs_proofs test_rs_proofs.random test_rs_proofs.review test_rs_proofs.omissions test_rs_proofs.delivery test_rs_flow_rules test_rs_flow_rules.projects test_rs_flow_ops test_rs_flow_ops.review test_rs_flow_ops.stories test_rs_flow test_rs_proofs_places test_rs_proofs_places.random test_rs_proofs_places.review test_rs_factory_verify test_rs_factory_verify.trees test_rs_factory_verify.written test_rs_factory_verify.ends test_rs_factory_verify.twins test_rs_factory_verify.unseen test_changes test_changes_state test_take test_twins test_twins.parity test_twins.projects test_twins.protections test_unseen test_switch test_on_agent test_program test_program_store test_program_history test_program_build test_program_planted test_program_projects test_program_update test_rs_base test_agent_template_placeholders test_steering test_hooks test_soul_md test_portable_template test_target_clis test_plugin_adapters test_token_limit test_zones test_m1 test_team_policy test_m3 test_session_brief test_work_brief test_staged_checks test_check_plan test_hook_runner test_inventory test_update test_update_render test_capability_matrix test_docs_contract test_m5_e2e test_m4 test_release test_init_apply test_telemetry test_panel test_panel_actions test_panel_decide test_panel_update test_panel_orders test_orders test_create test_digest test_trace test_proofs test_proofs_flow test_proofs_end test_spec_dirs test_modules test_install test_install_complete test_install_existing test_install_settings test_install_git test_install_e2e"
# The longest start first, so that none is left alone at the end. A name that is no suite is left out.
SLOW_SUITES="test_panel_decide test_panel_actions test_update test_update_render test_proofs test_proofs_flow test_proofs_end test_panel_update test_panel test_orders test_create test_panel_orders test_telemetry test_modules test_install_settings test_init_apply test_m5_e2e test_program_projects test_program_update test_program_store test_rust test_rust_code test_rust_kept test_rs_base test_program_build test_program_planted test_ported test_rs_kernel test_rs_records test_rs_modules test_rs_inventory test_rs_events test_rs_log test_rs_interfaces test_rs_judge test_rs_checks_run test_rs_checks_run.review test_rs_checks_turns test_rs_checks_turns.limits test_rs_checks_stacks test_rs_checks_stacks.review test_rs_checks_quality test_rs_checks_quality.mutations test_rs_checks_edit test_rs_checks_edit.random test_rs_checks_edit.more test_rs_checks_edit.review test_rs_checks_phase test_rs_checks_phase.more test_rs_checks_phase.review test_rs_pace_run test_rs_pace_run.prior test_rs_pace_run.review test_rs_pace_groups test_rs_pace_groups.limits test_rs_pace_groups.review test_rs_pace_plan test_rs_pace_plan.review test_rs_proofs_code test_rs_proofs_code.random test_rs_story.clone test_rs_story.entries test_rs_story.faults test_rs_story.installation test_rs_story.mixed test_rs_story.python-installation test_rs_story.python test_rs_story.revoke test_rs_story test_rs_story.today test_rs_gates test_rs_gates.program test_rs_integrate test_rs_integrate.ends test_rs_integrate.git test_rs_integrate.queue test_rs_integrate.race test_rs_integrate.random test_rs_integrate.review test_rs_integrate.records test_rs_verify_queue test_rs_verify_queue.ends test_rs_verify_queue.place test_rs_proofs test_rs_proofs.random test_rs_proofs.review test_rs_proofs.omissions test_rs_proofs.delivery test_rs_flow_rules test_rs_flow_rules.projects test_rs_flow_ops test_rs_flow_ops.review test_rs_flow_ops.stories test_rs_flow test_rs_proofs_places test_rs_proofs_places.random test_rs_proofs_places.review test_rs_factory_verify test_rs_factory_verify.trees test_rs_factory_verify.written test_rs_factory_verify.ends test_rs_factory_verify.twins test_rs_factory_verify.unseen test_changes test_changes_state test_take test_twins test_twins.parity test_twins.projects test_twins.protections test_unseen test_switch test_on_agent test_install_git test_staged_checks test_install_complete"
# These render adapters into the repository root, so they share one lane.
ROOT_SUITES=" test_cli_adapter_parity test_steering test_hooks test_portable_template test_target_clis test_plugin_adapters "

registered=$SUITES
if [ -n "${SMFF_ZONES:-}" ]; then
	from=${SMFF_ZONES_FROM:-$ROOT_DIR}
	said=$(bash "$from/.agents/program/run.sh" "$from" zones --root "$ROOT_DIR" "$SMFF_ZONES" 2>&1) || said="all $said"
	unset SMFF_ZONES SMFF_ZONES_FROM
	chosen=$(sed -n '1{/^zones ./!q;};2s/^suites //p' <<<"$said")
	for t in $chosen; do
		case " $registered " in *" $t "*) ;; *) said="all: $t of tests/zones.txt is no suite"; chosen=""; break ;; esac
	done
	[ -z "$chosen" ] || SUITES=$chosen
	echo "  ${chosen:+Only }${said%%$'\n'*}"
fi
if [ -n "${HARNESS_CHECK_PART:-}" ]; then
	case "$HARNESS_CHECK_PART" in
		[1-9]/[1-9]) part=${HARNESS_CHECK_PART%/*}; parts=${HARNESS_CHECK_PART#*/} ;;
		*) part=1; parts=0 ;;
	esac
	[ "$part" -le "$parts" ] || { echo "HARNESS_CHECK_PART must be a part and how many there are, as 2/4" >&2; exit 2; }
	# Elsewhere one part would look like a whole check that passed.
	[ "${CI:-}" = true ] || { echo "HARNESS_CHECK_PART is only for CI, where other computers run the other parts" >&2; exit 2; }
	unset HARNESS_CHECK_PART
	# In turns from the longest, so that no part has all of those.
	turn=0; seen=" "; SUITES=""
	for t in $SLOW_SUITES $registered; do
		case " $registered " in *" $t "*) ;; *) continue ;; esac
		case "$seen" in *" $t "*) continue ;; esac
		seen="$seen$t "
		[ $((turn++ % parts + 1)) -ne "$part" ] || SUITES="$SUITES$t "
	done
	echo "  Part $part of $parts of the suites: $SUITES"
fi

cpus=$(getconf _NPROCESSORS_ONLN 2>/dev/null)
case "$cpus" in ""|0*|*[!0-9]*) cpus=4 ;; esac  # a word here would end Bash 3.2 with exit 0
half=$((cpus / 2))
jobs=${HARNESS_CHECK_JOBS-$((half < 1 ? 1 : half > 4 ? 4 : half))}
if [ "${HARNESS_CHECK_SERIAL:-0}" = "1" ]; then jobs=1; fi
case "$jobs" in
	[1-9]|[12][0-9]|3[0-2]) ;;
	*) echo "HARNESS_CHECK_JOBS must be an integer from 1 to 32" >&2; exit 2 ;;
esac
logs=$(mktemp -d) || exit 2
trap '[ -n "${kept:-}" ] || rm -rf "$logs"' EXIT
run_suite() {
	local start=$SECONDS rc
	bash "$ROOT_DIR/tests/$1.sh" >"$logs/$1.log" 2>&1
	rc=$?
	echo "$rc" >"$logs/$1.rc"
	echo "  $1 ended with $rc in $((SECONDS - start)) s"  # the results come together at the end
}
exists() { [ -f "$ROOT_DIR/tests/$1.sh" ]; }

# Every lane takes the next suite that nobody took: the shell makes the file only when it is not there, so one of them has it.
run_free() {
	for t in $1; do
		exists "$t" && (set -C; : >"$logs/$t.taken") 2>/dev/null && run_suite "$t"
	done
}
# One lane owns the root: it runs those suites first, and then helps with the others.
free=""
for t in $SLOW_SUITES $SUITES; do
	case " $SUITES " in *" $t "*) ;; *) continue ;; esac
	case "$ROOT_SUITES" in *" $t "*) ;; *) free="$free $t" ;; esac
done
if [ "$jobs" -eq 1 ]; then
	run_free "$SUITES"
else
	(run_free "$ROOT_SUITES"; run_free "$free") &
	for ((lane=1; lane < jobs; lane++)); do
		run_free "$free" &
	done
	wait
fi

status=0
for t in $SUITES; do
	if ! exists "$t"; then
		echo "  [FAIL] Missing required tests/${t}.sh"
		status=1
	elif [ "$(cat "$logs/$t.rc" 2>/dev/null)" = "0" ]; then
		echo "  [PASS] ${t}"
		grep '^SKIPPED: ' "$logs/$t.log" | sort -u | sed 's/^/        /'
	else
		echo "  [FAIL] ${t} (bash tests/${t}.sh to reproduce); whole log: $logs/${t}.log"
		kept=1
		grep -E '^(FAIL|ERROR): ' "$logs/$t.log" 2>/dev/null | head -n 20 | sed 's/^/        /'
		tail -n 15 "$logs/$t.log" 2>/dev/null | sed 's/^/        /'
		status=1
	fi
done
# A suite on disk that nobody registered would silently never run.
for path in "$ROOT_DIR"/tests/test_*.sh; do
	name=$(basename "$path" .sh)
	case "$name" in *[!a-z0-9_]*) continue ;; esac
	case " $registered " in *" $name "*) ;; *) echo "  [FAIL] tests/${name}.sh is not registered in tests/run-suites.sh"; status=1 ;; esac
	grep -q '^\. .*/isolated\.sh"$' "$path" || { echo "  [FAIL] tests/${name}.sh does not source tests/isolated.sh"; status=1; }
done
exit "$status"
