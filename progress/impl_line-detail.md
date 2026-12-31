## Traceability R<n> ↔ test

From the names of the tests in the files this feature changed (`trace`); a row no
test name covers keeps what was written in it by hand.

| R | Tests |
|---|---|
| R1 | `rs/chain/tests/chains.rs::r1_a_verification_that_failed_and_one_that_was_cut_are_not_done`<br>`rs/chain/tests/chains.rs::r1_above_sixty_steps_what_ended_is_one_that_opens`<br>`rs/chain/tests/chains.rs::r1_r2_phases_by_hand_take_their_time_from_their_branches`<br>`rs/chain/tests/chains.rs::r1_r3_a_feature_whole_has_each_step_and_each_wait`<br>`rs/chain/tests/chains.rs::r1_the_answer_has_its_shape_and_a_digest_of_what_it_says`<br>`rs/chain/tests/chains.rs::r1_without_a_log_all_is_deduced_or_not_recorded` |
| R2 | `rs/chain/tests/chains.rs::r1_r2_phases_by_hand_take_their_time_from_their_branches`<br>`rs/chain/tests/chains.rs::r2_a_phase_never_says_that_checks_passed_without_a_record`<br>`rs/chain/tests/chains.rs::r2_a_phase_that_was_opened_again_ends_with_its_last_pass`<br>`rs/chain/tests/chains.rs::r2_phases_at_the_same_time_share_a_column` |
| R3 | `rs/chain/tests/chains.rs::r1_r3_a_feature_whole_has_each_step_and_each_wait`<br>`rs/chain/tests/chains.rs::r3_a_wait_that_goes_on_has_no_seconds`<br>`rs/chain/tests/chains.rs::r3_nobody_worked_only_where_the_log_tells_who_works` |
| R4 | `rs/chain/tests/chains.rs::r4_a_merge_of_its_spec_or_of_a_later_fix_is_not_its_entry_in_the_main_line`<br>`rs/chain/tests/chains.rs::r4_the_branches_of_a_feature_are_its_own_and_not_those_of_another` |
| R5 | `tests/bun/rs-page-chain.test.js` "r4 r5 from a phase to its pieces and to its agents, …" |
| R6 | `rs/chain/tests/chains.rs::r6_what_comes_next_is_the_first_step_without_an_end` |
| R7 | `tests/bun/rs-page-chain.test.js` "r7 a chain fits from 360 px to a wide window, …" and "r1 r2 r3 r6 r7 by keyboard: a chain opens, …"; `tests/bun/rs-panel-chain.test.js` (r7) |
| R8 | `tests/bun/rust-check.js` (limits of `chain` and `panel`); `tests/bun/panel-functions.test.js` "r10 of FEAT-027 and r8 of FEAT-028: …" |

## Review
Two reviewers that did not build it, one for the Rust and one for the page, three rounds each.
- Round 1: 9 major, 9 minor. Round 2: 2 major (a merge whose text names no feature; a chain without any time did not open). Round 3: both approve.
- Can wait: long chains leave free room at the right in wide windows; titles of agents last 14 days in the log, so an old phase can lose who built it.
