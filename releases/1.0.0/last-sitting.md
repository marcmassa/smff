# The last sitting of the small-team pilot

Draft of 2026-12-31. Nobody has done it yet. It is for one person, with their agent, in **the pilot project**. It completes the report
`docs/pilots/drafts/small-team-app.json`, which has 4 of 6 exercises: the handoff and the recovery are missing, and so are three measures.
The update and one approved change have to be repeated on the version that will be published.

The order is chosen so that nothing is done twice: the recovery is the undoing of the update itself, and the handoff is in the middle of
the one change.

**How to read the steps.** *Panel* is what you press; *terminal* is the same without it, in the SMFF checkout unless it says another place.
`<P>` is the folder of the pilot project. The names of the buttons are those of 2026-12-31: look at them again when FEAT-030 and FEAT-032 are in.

## Before you begin

| | Check | If not |
|---|---|---|
| 1 | The candidate is the last commit of main in the SMFF checkout, and `.agents/schemas/versions.json` says `1.0.0`. The panel installs that commit; a terminal installs the folder as it is, so `git status` has to be clean | Stop. A sitting on 0.9.0 does not count for 1.0.0 |
| 2 | `verify --status <candidate>` exits 0 | Run `verify <candidate>` first. 3 does not serve |
| 3 | `./rs/build.sh` was run in that checkout | Run it |
| 4 | In `<P>`: the main line, `git status` clean, no order, talk or verification at work | Finish or stop them |
| 5 | `<P>` has no active `team_policy` | It cannot update: `docs/maintenance.md`, "From a version in Python" |
| 6 | If `<P>` is still on a version in Python: `python3` is here | The step back needs it |

Choose the change now: **small, useful, with something to see and a test, and in two phases**. Not a defect: `/fix` has no spec to approve.

Keep a sheet with four things: **times**, **refusals** (each time that SMFF says no), **doubts**, and **commits**.

## 1. Update to the candidate

1. In `<P>`, run `./.agents/bootstrap.sh version` and `git rev-parse HEAD`. **Note** both, and the time: the clock of *onboarding* starts here.
2. *Panel*: `./panel.command` → **Projects** → the button **Update…** of the project → read the plan → **Complete the plan** → **Update** →
   confirm. If it does not begin because of files that change together, run the `update-accept` that it prints, and look again.
   *Terminal*: `./.agents/bootstrap.sh update-plan <P> --render`, and then `update-apply <P> --plan <digest> --render`.
3. **Note** the files that changed, the conflicts, and whether you understood what the plan said without help.
4. In `<P>`: `./.agents/bootstrap.sh version` says 1.0.0, and `./check.sh` passes. **Note** the time when it passed.

Commit nothing yet. **To go back:** step 2 is the way back.

## 2. Recovery

1. *Panel*: open the project → "Last change by SMFF" → **Undo…** → confirm. *Terminal*: `./.agents/bootstrap.sh update-restore <P>`.
2. If you had to accept files, it undoes one step each time. Its answer says which in `restored`: go on until it is the update, and not an
   `accept-…`. Not once more.
3. In `<P>`: `version` says that of before, `git status` is as it was in 1.1, and `./check.sh` passes. **Note** the three, and how long it took.
4. Update again, as in 1.2 and 1.4. Decide the conflicts that you want: **Use SMFF's file** or **Keep the project's**.
5. Look at `git diff`, and commit in `<P>`. **Note** the commit and the time: the clock of *onboarding* stops here, without the time of
   this part 2.

If it refuses to undo because a file was edited later, that is right: it names it. **Note** it. If an update is left half done, only
`update-restore` works, and it is the way out.

## 3. One approved change, with a handoff

1. In `<P>`, open your agent and give it the change with `/spec`. It ends in `spec_ready`. **Note** the time: the clock of *waiting for approval* starts.
2. Read it. *Panel*: **Line** → the feature → **Read its spec and approve it** → requirements and design to their end → answer its questions →
   your name → confirm. Then **Start it**. *With the agent*: say that you approve it, and `/approve`. **Note** the time of the approval.
   If you ask for changes, note it: the clock goes on.
3. Tell the agent: "Do `/implement`, but only phase 1. Commit it. Then write `progress/current.md` with the aim, what changed, how the checks
   ended, what is still to decide and the next step with its command. Commit that too, and stop."
4. **Handoff.** Close that session. Open a **new one**, with another agent CLI if the pilot project uses two, and say only: "Go on with the
   feature in progress." **Note** the commit of `progress/current.md`, whether the new session began with phase 2, and each thing that you had
   to explain again.
5. When phase 2 is built: `/done`. It runs the checks, gives the review to an agent that did not build it, merges and closes. You do not waive the
   review: then the exercise would not count. **Note** the rounds of review, what each one found, the merge commit, and that the feature says `done`.

**To go back:** before the merge, `git switch` to the main line and leave the branch; the feature goes to `blocked` with
`workflow-transition --feature-id <ID> --target blocked --reason "<why>"`. After it, `git revert -m 1 <merge>`.
If a gate says no, do what it says; do not go round it.

## 4. The three measures

They describe this sitting only, and the report has to say so.

| Measure | How it is counted |
|---|---|
| `onboarding_minutes` | From 1.1 to 2.5, without part 2.1 to 2.3. It is the time to have the project at work on the new version, **not** that of a first installation |
| `approval_wait_minutes` | From `spec_ready` to the recorded approval. With `insight`, `.git/smff/activity.jsonl` has both: `feature transitioned` to `spec_ready`, and `approval recorded` |
| `false_blocks` | Of your refusals, those where the work was right and SMFF was wrong. One that stopped a true fault, or that asked for a step that was missing, is not one. Write each one in a line, also when there are 0 |

## 5. The report

In the SMFF checkout, in `docs/pilots/drafts/small-team-app.json`:

1. `framework_version`, and those of `approved_change`, `upgrade` and `recovery`: `1.0.0`. `date_range.to`: today.
2. `handoff` and `recovery`: `done: true`, with `notes` and `evidence_ref`. Rewrite the notes that say "Still to do".
3. The three measures, and in `how_counted` how each was counted. If this change had rounds of review, add them to `rework_count` and say it.
4. `unresolved_issues`: say for the one that is there whether it still happens, and add yours. An install now follows
   `.agents/INSTALL.md`, which does ask what will be built.
5. Read it whole. If it is what happened, fill in `human_review`: `reviewed`, `reviewer_role` (`maintainer`) and `evidence_ref`. No names, code or secrets.
6. `git mv` it to `docs/pilots/small-team-app.json`, take "DRAFT" out of `status`, and correct its row in `docs/pilots/README.md`.

These files are not in the candidate: which commit has the tag is a question for the owner, in the amendment of FEAT-010.

**It is complete when** the six exercises say `done`, the three on the version say `1.0.0`, the five measures have a figure and a person
who took part has reviewed it. If the code of the candidate changes later, the owner decides which parts are repeated.
