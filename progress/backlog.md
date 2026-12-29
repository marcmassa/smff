# Backlog

Prioritized list of pending features for the project.

## P0 — Critical (current sprint)

## P1 — Important (next sprint)

## P2 — Nice to have (whenever possible)

## Technical / Debt

- [ ] Codex and Antigravity still need the command file by name. Publishing each command as a skill would add a public interface.
- [ ] After a merge on a dirty main line, `trace` sees only local changes by default. Guessing which work belongs to the feature would change attribution. Pass `--base` with the pre-merge revision.
- [ ] Installed projects keep their own `.gitignore`. Adding the two Cursor rules automatically would override project ownership. See `docs/maintenance.md` for the rules.
- [ ] Team evidence accepts Python and shell test symbols. Accepting other languages requires a decision on which symbols the gate can validate.
- [ ] An install from an intermediate version lost in a squash looks newer to the panel. The owner must decide when it is safe to allow a potential downgrade. The terminal can still update it.
- [ ] Agents shows an interruption as finished. Distinguishing it from a normal stop requires a different activity log event.
- [ ] `approvals --questions` counts numbered table rows only. Supporting lists as the page does needs a public rule for numbering, defaults and duplicate questions across documents.
- [ ] The approval drawing can hide image addresses even when the text fits. The panel files are reserved for another agent. “All its text” shows the source.
- [ ] Creation still shows feature errors such as `FEAT-001 status`. Replacing the field names changes the wording tested in both languages and needs agreed translations.
- [ ] A later revert does not invalidate receipt of a squash. FEAT-020 explicitly leaves later reversions outside the proof. A new warning needs the owner's decision.
- [ ] `update-plan` and `update-remove` keep an edited `check.sh` marked `seed`. That is also how `update-keep` records project ownership, so overriding it would change the contract.
- [ ] Both update plans omit extra files in `.agents/lib/` outside the inventory. Listing them would change the plan and its digest.
- [ ] Git settings can change between inspection and execution. The security review of `fix/after-create` accepted this race.
- [ ] An order note can outlive its folder and require manual deletion. The same security review accepted retaining the note.
- [ ] A stalled project can keep a panel reader busy after the response returns. The same security review accepted the occupied reader.
- [ ] From "what each agent does" (2026-12-27): an order that continues another is called by its own text, which can be only "Yes"; a session that ended is ringed with its sub-agent when that one is picked. Bytes free: `panel` some 370, `orders` 13: the next change in either needs room first. An order cut without a recorded end, whose session never ended in the log, is still at work for up to 12 hours.
- [ ] No test sees that the sheet of the orders goes on once: without `{ once: true }` in `leave` (orders.js) all pass. Close it twice in one.
- [ ] An order that its CLI refuses, for example by a filter of the provider, ends as "fail" with no reason (`why` is null, 2026-12-27). FEAT-022 keeps the reasons of a closed list.
- [ ] Panel of today, in Python, from the reviews of the one in Rust (2026-12-28): a password with a space, or in `?token=`, is shown; a CLI whose help leaves a process behind; "approve" is offered for a status with a space at its end and for a linked `feature_list.json`. The one in Rust corrects them, or its `GAP.md` says it.
- [ ] The seal of a release proves that it is whole, not that it is of the commit that it names.
- [ ] `update-keep` of a link where SMFF no longer has a file repeats for ever: with `.agents/harness/harness.sh` of 0.9.0 replaced by a link, `update-keep <project> .agents/harness/harness.sh` answers `project_owned`, and each `update-plan` says `conflict … (symlink in path)` again. `plan_update` asks whether it is a link before whose it is; `panel-rs/src/inventory.rs` does the same.
- [ ] A new spec folder half made is read in two ways: with `specs/one/` whole and `specs/F-1-one/` with only `requirements.md`, `brief`, `phase-brief`, `spec-check` and `trace` read `specs/one/` (they look for `tasks.md`), and `workflow-validate` says `missing spec artifact: design.md` of the new one. `find_spec_dir` with a marker and `gate_spec_dir` in `spec_paths.py` do not agree; `rs/kernel/src/spec_paths.rs` has the same.
- [ ] The panel shows a retired feature as one that waits: FEAT-009, `blocked` from `spec_ready` with an approval, is counted under "ready" (`placed` in `projects.js` and `place.js`) and has a card "Unblock" (`waiting` in `panel_model.py`). There is no state `retired`, and the module has some 7 bytes left.
- [ ] A feature that was `blocked` returns to `spec_ready` with the approval that it had, if its spec did not change. For FEAT-009, retired, that is not wanted; its description says that it is retired. To ask for a new approval would also ask it of work that was only parked, so it is a decision of the owner. Until then `workflow-validate --target spec_ready` says `not-recorded` of an approval that is there.
- [ ] What ends an order trusts, for its children, the record and any process with the name of the order in its words: an editor that has open the `answer.md` of an order that nobody follows gets SIGTERM with `--stop`. A project that can write in `.git/smff` can already run what it wants as the person, so it is for mistakes and not a wall (`order_processes.py: strange, marked`, `order_run.py`).
- [ ] The note of an update on what uses a retired command reads `help.txt` of the project, and not the scripts that a check or a hook calls: without that file, or by a script of its own, it says nothing (`update_modules.py: notes`).
