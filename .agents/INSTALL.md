# Installing SMFF

The person knows their project. They need no SMFF knowledge. They answer step 2 and agree to one page in
steps 5 and 6. You do the rest. Read this whole page, then follow the steps in order.

- `<smff>` is the SMFF checkout containing this page. Given a URL, run `git clone <URL> <folder>` outside
  `<project>`, the installation folder.
- You need Bash, Git 2.38 or later and the program of SMFF, which each computer has once. In `<smff>`,
  `./.agents/bootstrap.sh program --version` prints `smff` and a digest when it is here. If not, run `./rs/build.sh` there: it needs Rust.
  Without Rust, ask the person for the file and the order that another computer makes with `./rs/build.sh --pack=<target>`, and run that order in
  `<smff>` ([both ways](../docs/framework-overview.md#the-program)). Install neither Rust nor a program from elsewhere without their yes.
- Talk to the person in their language and in plain words. Write `PROJECT.md`, `README.md` and `DESIGN.md` in
  their language, headings too; SMFF's own files stay in English. Do not name SMFF in the project's own files (those
  three, `steering/`, `feature_list.json`).
- Never delete or overwrite a file that SMFF did not write. When one is in the way, ask the person, and move it
  only after their yes ([Something is in the way](#something-is-in-the-way)).

## 1. Prepare the folder

If `<project>` has `.agents/agentic.json` or `.harness/installed.json`, SMFF is there already: go to
[Already installed](#already-installed). Otherwise:

```
git -C <project> status --short
git -C <project> switch -c smff-install
```

Done when the first prints nothing and the second prints `Switched to a new branch 'smff-install'`. If the
person says no later, see [The person says no](#the-person-says-no).

- `cannot change to`, or `not a git repository` in an empty folder: `mkdir -p <project> && git init <project>`, which
  prints `Initialized empty Git repository`. No branch is needed.
- `not a git repository`, and the folder has files: tell the person that only Git could undo the install, and go on
  only if they agree.
- `status` prints lines: changes that are not committed. Ask the person to commit them, or to let you; do not go on
  with them.

## 2. Ask about the project

Ask in one message, in their language. Skip questions already answered. In a repository, first read the
README and code layout and report your findings instead of asking question 3. For "I do not know", propose
an answer with a reason and use it unless they object.
Add no question about SMFF's settings ([How the answers decide](#how-the-answers-decide)).

```
1. What do you want to build, and what problem does it solve?
2. Who will use it, and roughly how many people?
3. Is there anything already built, or something it must connect to?
4. Which technologies do you want or have to use? "You choose" is a good answer.
5. What must it respect: budget, dates, personal data, where it has to run?
6. Who will work on it, does someone else have to approve the work, and will the code be public or private?
```

Done when each question has an answer, or a proposal of yours that the person accepted.

## How the answers decide

The answers and the brief decide the settings; the person never chooses them. In step 12, say each choice
in one plain sentence.

| Known from | You choose | Where |
|---|---|---|
| Any project | the core and `factory`: each change verified in full, then merged | step 3: `--modules factory` |
| Answer 6: someone else approves or reviews the work | nothing: the core records who approved and who reviewed. Names are declared; if they must be proved, a rule of the server that asks for an approved pull request | step 12: say it |
| Four checks or more, or a Cargo workspace | `pace` too: light checks first, several at once. Off until the project declares `check_plan` (`docs/check-plan.md`) | step 3: add `,pace` |
| To follow the work | `insight` too: a local log | step 3: add `,insight` |
| To see all projects, or send work to agents | nothing: done from the copy of SMFF (`docs/panel.md` there), unless they ask for `panel`, `measures`, `orders` or `create` here | step 3: add them |
| To install SMFF in others | `fleet` too: updates and removal there | step 3: add `,fleet` |
| For whoever says yes to the work of agents | `changes` too | step 3: add `,changes` |
| Any project | not `program`: the core has it | nothing |
| Each language of "Technologies" in `PROJECT.md` | one implementer, with its folders | step 8: `--implementer` |
| Each one with tests or a linter | one check | step 10: `suggest-checks` |

## 3. Install the files

With the modules of the table:

```
<smff>/.agents/bootstrap.sh export <project> --modules factory
```

Done when it prints `Exported portable template to <project>` and `Modules: factory`. In a repository it can also
print `Kept as it was: README.md` (theirs stays, with no places to write) and `Added to .gitignore: <n> lines`;
there, look now for [files Git does not see](#files-git-does-not-see). From here on, run every command in `<project>`.

- `nothing was written: in the way there:` and a list: see
  [Something is in the way](#something-is-in-the-way), then run it again.
- `this checkout does not have the module`: `<smff>` is not a checkout of SMFF. Clone one.
- `the destination must not be inside the source repository`: the project cannot be inside `<smff>`. Clone SMFF elsewhere.
- `the folder above <project> does not exist`: create it with `mkdir -p`.

## 4. Write the brief

Open `PROJECT.md`. Under each heading a line `<!-- smff:write ... -->` says what goes there: replace that line with
the text, written from the answers. One page at most. "Architecture": the parts, what each does and how they talk, in a
small diagram. "Technologies": for each part, the one you recommend, why, and one alternative. In
a repository, describe what exists and what will change. Leave the line under `## Agreement` as it is.

```
./.agents/bootstrap.sh init --pending
```

Done when the only line of `PROJECT.md` it prints is the one under `## Agreement` (`Who agreed to this page ...`).
It also lists other files and exits 1: those are for step 9.

## 5. Show the brief

Show the person the whole of `PROJECT.md`, every line as it is in the file, not a summary, and ask whether it
describes what they want. In place of the line under `## Agreement`, say that nobody has agreed yet, and ask what name
to write there.

Done when the person has the whole page in front of them.

## 6. Wait for the answer

Stop here until the person answers. When they ask for a change, make it and go back to step 5. Only a clear yes to
this version moves on: a question, a silence or "I suppose so" is not one.

Done when the person has said yes to the page as it is now.

## 7. Write the agreement

Only after that yes: replace the line under `## Agreement` with who said yes and the date, such as
`Agreed by <their name> on <YYYY-MM-DD>.`, in their language. Never write it before their yes, or to make a command pass.

```
./.agents/bootstrap.sh init --pending
```

Done when it prints no line of `PROJECT.md`.

## 8. Shape the installation

```
./.agents/bootstrap.sh init --apply --clis <cli>[,<cli>] --implementer '<language>=<glob>[,<glob>]'
```

- `--clis`: the CLI you run in, and any other the team uses, from `opencode`, `gemini-cli`, `claude-code`, `cursor`,
  `codex` and `antigravity`. `./.agents/bootstrap.sh init --plan` names those it sees, and
  `./.agents/bootstrap.sh detect --clis` why; ask the person when unsure.
- `--implementer`: one for each language of "Technologies", with the folders of its part, such as
  `--implementer 'python=src/**,tests/**'`. Without a language, leave it out: one implementer does everything.
- `--add <name>`: another role, only when the answers call for one; `.agents/commands/init.md` lists them.
- A `CLAUDE.md` of the team hides `AGENTS.md` from Claude Code (a render warns that CLAUDE.md exists without an
  `@AGENTS.md` import). With `claude-code` and the person's yes, add the line `@AGENTS.md` at its top; change nothing
  else in it.

Done when it prints `init --apply: sub-agents: ... | CLIs: ...` and then `init: ADAPTING, <n> places to write`: it
worked, and step 9 writes those places. `init: COMPLETE` appears only when nothing was left, and never later.

- `the brief, PROJECT.md, comes first`: steps 4 to 7 are not done, and the lines below it say where. Nothing changed.
- `SMFF has no record of writing` and a list: nothing changed. See [Something is in the way](#something-is-in-the-way),
  then run it again.
- `subagents[] is not empty`: this step is done already. Go on with step 9.
- `placeholders to replace` and some files, after `--add`: write each of those files now, as its headings ask, then
  run `./.agents/bootstrap.sh --all --yes`.

## 9. Write what is left

```
./.agents/bootstrap.sh init --pending
```

Each line is `<file>:<line>: <what to write there>`, and the last one `init: <n> places to write`. Replace each
marker line with its text, from `PROJECT.md` and, in a repository, from the code:

- `README.md` and `DESIGN.md`: in the person's language.
- `steering/<name>.md`: the conventions every agent follows here. When there are none yet, delete that file: it is
  SMFF's, still with its marker. Register each one you write in `"steering"` of `.agents/agentic.json`, or no agent is told to read it:
  `{"name": "<name>", "file": "steering/<name>.md", "applies_to": ["*"]}`. Then run `./.agents/bootstrap.sh --all`.
- `feature_list.json`: `"project"` is the project's name. Add the first features of `PROJECT.md`, in their order, such
  as `{"id": "FEAT-001", "name": "book-a-room", "title": "Book a room", "description": "<one sentence>", "type": "feat",
  "status": "pending", "sdd": true, "priority": "P0", "agent": "python-implementer", "sprint": "S1"}`, where
  `"agent"` is the implementer that builds it.

Done when it prints `init: nothing left to write` and exits 0.

## 10. Add the project's checks

```
./.agents/bootstrap.sh suggest-checks
```

It prints, as JSON, the checks for the technologies it finds, or `[]` when it knows none. Adapt each one to
the commands the project really uses (its README, its CI) and add it to `"quality_checks"` in `.agents/agentic.json`:
lint on `edit`, unit tests on `phase` and `delivery`, slow suites on `delivery` (what `./check.sh` runs), each with the `paths` it depends on
([quality checks](../docs/quality-checks.md)). A check whose tool is not installed here fails `./check.sh`: leave it
out or mark it `"required": false`.

Done when each technology with tests or a linter has its check, also when it printed `[]`: add the command that runs the
tests that the project already has. When there are none yet, say in step 12 that the first feature adds them.

## 11. Check everything

```
./check.sh --quiet
./.agents/bootstrap.sh init --pending
```

Done when the first prints `check.sh: PASS (<n> checks passed)` and both exit 0: the install is complete. Do not
rely on `init --validate`, which can say COMPLETE too early. When `./check.sh --quiet` fails,
`./check.sh` shows why: a place left goes back to step 9; a project check that fails needs its command fixed, or
the person's answer.

## 12. Tell the person

In their language, in a few lines:

- that the project is ready, and each choice of [the table](#how-the-answers-decide) in one plain sentence with
  its reason;
- each file you moved, and where it is now;
- the first feature, and that typing `/spec` in a new session starts it: `/harness-spec` in Cursor; in Codex and
  Antigravity, that asking "Follow .agents/commands/spec.md" does;
- when others work on it: that each computer needs the program once, and that each person runs `./.agents/bootstrap.sh --all` after
  getting the project from Git, which does not carry the files of the CLIs. Until then their checks stop and say what to run;
- that they restart their CLI (close it and open it here).

With more than one of `main`, `master`, `trunk` and `develop`, ask which one receives finished work, and write it:
`"proofs": {"main_line": "<branch>"}` in `.agents/agentic.json`. Show `git status --short` and offer to commit,
in an empty folder too; commit only after a yes, with the files of [Files Git does not see](#files-git-does-not-see). Then offer to bring the branch `smff-install`, if you made it, into
the one it came from, where the first feature starts: `git switch - && git merge smff-install`, or a pull request.

SMFF's Git hook, which refuses a commit with a file over 20,000 bytes (`.githooks/README.md`), is off. If the person wants it and the
project has no hooks, `git config core.hooksPath .githooks` turns it on in each clone.

Done when the person has read it and knows the next step.

## Something is in the way

`export`, `init --apply` and each render write nothing when a file or folder of the team is where SMFF puts one, and
list each, with a reason in brackets when it is not simply a file. Never delete or overwrite a file of the team. For
each line: tell the person what it is and what you propose, wait for their yes, do it, and tell them in one sentence
what moved where. Then run the step again.

| The list says | What to do, after the person's yes |
|---|---|
| a path alone | A file of the team where SMFF writes one, such as its `AGENTS.md`. Move it: `git mv <path> docs/previous/<path>` (`mv` if Git does not track it; `mkdir -p` the folder first). Carry what still holds into `PROJECT.md` or `steering/`. |
| a path alone, with the settings of a CLI | Move it the same way, and carry what still holds into the other file that CLI reads, never into the generated one: in Claude Code, `.claude/settings.local.json`. Git ignores it: for the rest of the team to have those rules, `git add -f` it. If the CLI reads no other, the person chooses: their file and SMFF without that CLI (leave it out of `--clis`), or the new one. |
| `(a folder where a file goes)`, `(a file where a folder goes)`, `(a link or a file where a folder goes)`, `(a link)` | Move it the same way, to `docs/previous/`. |
| `(the same as <ours> on a disk that ignores case)` | Their name differs from ours only in case. Rename it to ours in two steps, such as `git mv Docs docs.tmp && git mv docs.tmp docs`, or move it. |
| `(another Git repository)` | A submodule, or a repository inside this one. Move it to another path (`git mv` moves a submodule) and tell the person what pointed to it. |
| `(no permission to read and write in it)` | The person gives you that permission (`chmod u+rwx <path>`), or installs as the owner of the folder. |
| `.gitignore (a link, or no regular file)`, `(not plain text)`, `(no permission to read it)`, `(no permission to write in it)` | The person makes `.gitignore` a plain text file that you can read and write. SMFF only adds the lines it lacks. |

## Files Git does not see

In a repository, after step 3, run `git status --short --ignored`. Each `!! <path>` is ignored by Git.

- `.harness/` and the folders of the CLIs (`.claude/`, `.gemini/`, ...) are ignored on purpose. Of
  `.harness/`, commit only `.harness/installed.json`, the record of what was installed. A rule of the team can hide it: `git add -f
  .harness/installed.json` works in both cases. The rest stays on this machine, `.harness/generated.json` too.
- Any other path that SMFF wrote, such as `specs/`, is hidden by a rule of the team: `git check-ignore -v <path>`
  names it. With the person's yes, `git add -f <path>`, or they change their rule.
- New files in `.agents/skills/` always need `git add -f`. So do new files of the team in a folder of a CLI: the lines
  SMFF added to `.gitignore` leave alone the files Git already tracks there, but hide new ones.
- The lines SMFF added to `.gitignore` can also hide new files of the team, in a folder such as `build/` or `dist/`
  that holds their source: compare them with `git ls-files`. Take out, with their yes, a line that does.
- `clean`, which runs inside `init --apply` and when the CLIs change, deletes only generated files that nobody
  changed. Tell the person of each line `kept:` or `moved:` that a command prints: a file that somebody changed stays, and
  one that may hold their edit goes to `.harness/cleaned/`.

## The person says no

In a repository, this gives them back their branch.
`update-remove` takes out only the files of SMFF that nobody changed, and keeps a copy in `.harness/backups/`; its first run changes nothing and prints the code of the plan.

```
./.agents/bootstrap.sh clean --all
<smff>/.agents/bootstrap.sh update-remove <project>
<smff>/.agents/bootstrap.sh update-remove <project> --plan <code>
```

Now move back each file that you moved with `mv`: Git does not have it. Then keep what you wrote in the branch
`smff-install` and go back:

```
git add -A && git commit -m "SMFF, not accepted" && git switch -
git status --short --ignored
```

If the commit fails, tell the person why, and do not skip their hooks. If `switch` finds no
branch to go back to, they were on a commit without a branch (`git switch --detach -`) or had no commit yet. The last line shows
what is left. `.harness/` is SMFF's: delete it only after their yes. Anything else can be theirs, `.agents/` too: ask before you touch it. In a
folder that was empty, ask what they want to keep.

## Already installed

A project with `.agents/agentic.json` or `.harness/installed.json` has SMFF. There, `./.agents/bootstrap.sh brief`
says how far the install got:

- `init: FRESH` and `PROJECT.md` still has its markers: go on with step 2, then step 4.
- `init: FRESH` and `PROJECT.md` agreed, or no `PROJECT.md` at all (an older install): go on with step 8.
- `init: ADAPTING`: go on with step 9. `init: PARTIAL`: follow the manual path of `.agents/commands/init.md`.
- No `init:` line: it is installed. Do not export again: update it, as `docs/maintenance.md` of `<smff>` says. Tell the
  person, and stop.
- `No program was run`: this computer has not the program of that project. Run the order that it prints.
