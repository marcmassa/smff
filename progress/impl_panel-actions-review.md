# FEAT-014: the final trial and the reviews (T22, T24)

## The whole panel (T22), on commit 7a3fb9b

Done with copies of two real projects without remotes or secrets, an invented project, and invented agent CLIs; Chromium without a window. After each step, what the
page said was compared with git and the files. The orders to the real CLIs are a trial apart.

- **Update (R4 to R7).** One copy (179 files, 30 different) and then both (179 and 199 files, about 2 s each). One file of SMFF taken, one kept.
  Undone, every file and its mode were as before, but for `.harness/backups`. An edit made after the update stopped the undoing, which named the file.
  When the generated files were rendered by hand after accepting a command, undoing left them, and said so with the command.
- **Modules (R9).** Put by dragging and taken by the button; put with the keyboard alone; put in two projects at once. Undone, every byte back. The one that a setting
  needs has no button, and its name is shown; dragging it does nothing and says nothing.
- **Approve, start, verify (R10, R12).** Read to the end, three questions answered, approved with an invented name. A text that changed while it was read, or
  just before the yes, was not approved. Started; a second feature was refused by `maxConcurrent`, with its reason. Verified in about 3 s.
- **Orders (R13 to R17), invented CLIs.** Read, continued, stopped, one that writes and one that fails. A new feature whose spec did not pass, corrected with the button,
  and then waiting for approval. Closing the panel ended the CLI in 1 s; the order said "stopped" and was continued with the next panel.
- **An agent that waits (R18).** `report --wait` printed the answer about 1 s after it was sent, exit 0; without an answer, exit 3 and how to read it later.
- **Look (R20).** Six views and six sheets at 390 and 1440 px, English in light and Spanish in dark: nothing wider than the page and no contrast under 4.5. With the keyboard
  alone: approve, start, a new feature sent and stopped.
- **39 projects, one whose git takes 6 s for each command.** First content in 3.4 s, all compared in 7.3 s, a view drawn in 23 to 42 ms, a changed file seen in 1.3 to 4.4 s,
  no task over 50 ms in the 15 s watched, 52 MB. The slow one says that it takes long and from when it is.

Not tried: repeating a verification that has a result (offered, not confirmed), a team policy, an update that fails halfway, a new feature that passes at the first attempt,
the time limit of an order, a screen reader, another browser.

It found 4 medium and 9 low defects, corrected in 2a48f00 and ef3d9ea but for one: Agents says "finished" of an order that was stopped, because the log has one end
for a turn. It is in `progress/backlog.md`.

## Orders to the real CLIs (T22)

Claude Code 2.1.355 and Codex 0.179.0, in an invented project outside of any other. The ten orders of T15 are in `impl_panel-orders.md`.

- **A new feature, one with each.** Both wrote a whole spec that passed the check of SMFF and stayed in `spec_ready`; nothing else moved, no code was written and nobody
  approved. Claude Code took about 2 minutes and left 4 questions; it ran `git ls-files` and `true`, which it lets through by itself. Codex took 14 min 40 s of its 15,
  with 11 requirements and 5 questions, and also created `progress/history.md`.
- **One of Codex, to read, stopped after 10 s:** its session was in the record 2 s after the start, and it ended as "stopped", with no file changed.

## Reviews (T24)

Each by an agent that had not written the code, in a clone of its own. Those of phases 1 to 7 and of the measures are in the other `impl_panel-actions*.md` files.

- **Security, phases 8 and 9, in rounds until 7a3fb9b.** Found and closed: a permission of commands that allowed any code (none is given now), a state that could not be
  known and was taken as good (the ledger `.approvals`), and hooks of the project in the order of a new feature. At 7a3fb9b no way was found to run a program
  through the panel, nor to approve or start without a confirmation. Its five remarks are corrected in 45e13df.
- **The page of orders, phase 10, twice:** 7 major and 6 minor findings, and then 4 more. All corrected.
- **What came after 7a3fb9b, looked at in ef3d9ea:** the five remarks are closed. One new finding stopped the merge: two open questions that differed only in a sign were
  joined, and the form showed the proposal of the other. Two small ones: a word after the fence of a code block was not seen, and the text on the hooks of Codex. The three
  are corrected in 4b12494. Accepted: the text of an order is compared just before it is sent, and a change in that moment gets through.
