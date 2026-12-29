# Design — Installation led by an agent

> Technical decisions to implement FEAT-012. Needs FEAT-011 (modules) done.

## Summary

The person answers a few questions; the agent writes one page with the architecture and the technologies; the
person agrees; the agent does the rest. What makes it finish in one round is a marker: every place the agent must
write holds a line that says what to write, one command lists the ones left, and nothing calls the installation
complete until there are none. The framework ships skeletons instead of its own documents, so there is nothing
to clean. Where there is code already, everything is prepared in a temporary folder and copied only if nothing
of the team is in the way.

**Supersedes** these requirements of FEAT-006, whose approved text does not change: R13 (an unfinished steering
file nobody declared does not fail; it does once a new project is initialised), R18 (a destination with files is
refused), R19 (`README.md`, `LICENSE`, `SECURITY.md`, `DESIGN.md` and `examples/` are SMFF's), R21 (one example
feature) and R27 (`./check.sh` passes right after `remove-examples`). R26 stays: a fresh export passes.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/INSTALL.md` | create | the path for the agent: questions, brief, choices, commands, end (R1, R2, R4, R10) |
| `.agents/skeletons/{PROJECT,README,DESIGN}.md` | create | what `export` writes; not exported themselves (R3, R5) |
| `.agents/lib/pending.py` | create | finds and lists the places to write; core, at most 120 lines (R6, R7) |
| `.agents/adapters/_common/render_export.py` | modify | temporary folder, taken files, skeletons, empty feature list, licence (R5, R8) |
| `.agents/bootstrap.sh`, `.agents/lib/bootstrap-lifecycle.sh` | modify | every step of `export` works on the temporary folder; `init --pending`; the final message (R6, R7, R8) |
| `.agents/adapters/_common/render_init_apply.py` | modify | needs the brief; refuses to replace files, before it writes the manifest (R3, R9) |
| `.agents/adapters/_common/render_core.py` (`write_file`) and `clean_adapters` in `.agents/lib/` | modify | the record of generated files; the list of files a render would write (R9) |
| `.agents/lib/checks/agents.sh`, `.agents/lib/session_brief.py` | modify | what is left to write fails and is shown (R7) |
| `.agents/lib/inventory.py`, `.agents/schemas/modules.json` | modify | `PROJECT.md` belongs to the project; the new files are core (R11) |
| `steering/*.md` | modify | their `TODO` line becomes a marker (R5) |
| `.agents/commands/init.md` | modify | follows `INSTALL.md`; keeps the manual path |
| `README.md`, `docs/framework-workflow.md`, `docs/framework-customization.md` | modify | the sentence for the person; the new path |
| `tests/install_support.py`, `tests/test_install.py`, `tests/test_install_texts.py`, `tests/test_install_e2e.py`, `tests/test_install.sh`, `tests/run-suites.sh` | create, modify | the helper that fills markers; tests of R1–R12 |
| `tests/test_portable_template.sh`, `tests/test_init_apply.py`, `tests/test_m5_e2e.py`, `tests/m1_support.py`, `tests/test_capability_matrix.py`, `tests/test_inventory.py`, `tests/test_update.py`, the export tests of FEAT-011 | modify | they assert the old export or initialise one: they use the helper and add their own feature |
| `tests/test_target_clis.sh`, `tests/test_plugin_adapters.sh`, `tests/test_m1_bootstrap.py` | modify | their files for `clean` come from a render, no longer written by hand (R9) |

## Signatures and Structures

The questions, as `INSTALL.md` gives them:

```
1. What do you want to build, and what problem does it solve?
2. Who will use it, and roughly how many people?
3. Is there anything already built, or something it must connect to?
4. Which technologies do you want or have to use? "You choose" is a good answer.
5. What must it respect: budget, dates, personal data, where it has to run?
6. Who will work on it, does someone else have to approve the work, and will the code be public or private?
```

`PROJECT.md`, at most one page. In the file each marker is alone on the line below its heading:

| Heading | Marker |
|---|---|
| title | the project's name |
| What it is | two or three sentences, from answers 1 and 2 |
| Limits | what it must respect or connect to, from answers 3 and 5 |
| Architecture | the parts, what each does and how they talk; a small diagram |
| Technologies | one per part, with the reason and one alternative |
| First features | three to five, in the order they give value |
| Agreement | who agreed to this page and the date, only after a yes |

```python
# .agents/lib/pending.py — core; standard library only
def is_new(root) -> bool                           # PROJECT.md exists, or the inventory lists it
def pending(root) -> list[tuple[str, int, str]]    # each place to write: file, line, instruction
def main()                                         # init --pending
```

It reads `PROJECT.md`, `README.md`, `DESIGN.md`, `steering/*.md` and `feature_list.json`, and nothing else: text
about markers elsewhere, as in this spec, is not a marker. A steering file may be written or deleted.

`.harness/generated.json` (not versioned) lists the files every render wrote, with their digests. `clean` deletes
those whose content is still that one. Without a record, as after a clone or in a project from before, it deletes
the files with the `AUTOGENERATED` header and those equal to what the render would write for that CLI, selected or
not; anything else stays and `clean` names it. The guards that exist stay as they are: `prune_generated` and the
old `CLAUDE.md` go by the header, and `prune_orphans` touches only `.agents/subagents/`.

How the answers decide, as a table in `INSTALL.md`:

| Known from | The agent chooses |
|---|---|
| Any project | the core and `factory` |
| Answer 6: someone else approves or reviews the work | `team` |
| Only if the person asks to follow what the agents do | `insight` |
| Only if this project will install SMFF in others | `fleet` |
| Each language in "Technologies" | one implementer, with the folders of that part |
| Each technology with tests or a linter | one project check, by `suggest-checks` |

## Algorithm / Flow

```
person   "Read .agents/INSTALL.md of <folder or URL> and install SMFF in this project"
agent    1. in a repository: a clean tree and a new branch, so that a no undoes everything
         2. asks the questions, one message        3. export --modules <by the answers>
         4. writes PROJECT.md                      5. shows it whole   6. waits; corrects until a yes
         7. writes the agreement                   8. init --apply
         9. init --pending: writes each place from PROJECT.md, and its first features in the feature list
         10. adds the project's checks             11. ./check.sh
         12. tells the person what is ready, each choice in one sentence, and the first feature
export   1. builds the whole project in a temporary folder beside the destination, with its modules and inventory
         2. compares: any file that exists in both is taken, except README.md and .gitignore
         3. nothing taken: copies, and takes a kept README.md or .gitignore out of the inventory; otherwise it
            lists them. The temporary folder goes in both cases
```

A taken file: `INSTALL.md` tells the agent to move it with `git mv` to `docs/previous/`, carry what still holds
into `PROJECT.md` or `steering/`, tell the person in one sentence, and run the step again. The settings file of a
CLI is moved the same way, and what still holds goes to the other file that CLI reads (in Claude Code,
`.claude/settings.local.json`), never to the generated one, which each render writes again. If the CLI reads no
other file, the person chooses: their settings, and SMFF without that CLI, or the new ones.

## Error Handling

| Condition | Response |
|-----------|-----------|
| `init --apply` with an unfinished brief | nothing written, exit 1, the places listed |
| The person says no to the brief | the agent changes it and shows it again; the agreement stays a marker |
| A file is taken, in `export` or in `init --apply` | nothing written, exit 1, all of them listed |
| `export` stops halfway through the copy | it deletes the files it had copied and exits 1 |
| Something left after `init --apply` | `init: ADAPTING, <n> places to write`, exit 0: the step worked and the work goes on |
| `./check.sh` with something left | fails and prints file, line and instruction |
| `./check.sh` before `init --apply` | as today: a fresh export passes, with its warning |

## Discarded Alternative

- **Comparing each file with its installed version.** It finds files nobody touched, but one changed line hides
  the rest of a template, which is how remains survive today. A marker covers each place and says what to write.
- **A form or a wizard in the terminal.** The person would face the framework's vocabulary, and the agent, who
  has the conversation, would be left out.
- **Generating the documents from the answers by script.** An architecture is a judgement; the script's part is
  to refuse an unfinished one.
- **Merging with a taken file.** Two sets of instructions or permissions in one file is a decision for someone who
  has read both.

## Risks and Edge Cases

- **An agent can delete a marker and write something poor.** A script cannot judge a text. An empty heading fails,
  the person reads the brief, and the new agent of Q4 measures the result.
- **An agent can write the agreement by itself.** It is a declaration, as approvals are without a team policy;
  `INSTALL.md` forbids it and the page shows who and when.
- **The end-to-end test fills the markers by script:** it proves the commands, not what an agent writes, asks or
  moves. Q4 does.
- **A team that versions its agent's folder** (`.claude/`, `.gemini/`): the lines added to `.gitignore` do not touch
  tracked files, but new ones there need `git add -f`. `INSTALL.md` says so.
- **The licence:** SMFF's must travel with its files, in `.agents/LICENSE`. The project gets none until the person
  decides; without one, all rights are reserved.
- Out of scope: installing from a package registry, and writing any code of the project.

## Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | In which language are `PROJECT.md`, `README.md` and `DESIGN.md` written? | The person's; the framework's own files stay in English |
| Q2 | How many technology options does the person see? | One recommended, with its reason, and one alternative |
| Q3 | Are the six questions these? | Yes, in one message; the agent may skip one already answered |
| Q4 | How is it proved with a real agent? | Before closing, a new agent that has only `INSTALL.md` and the answers of an invented person installs into an empty folder and into a small repository; the number of corrections is recorded, and it must be zero |
| Q5 | What happens to a file of the team that is in the way, such as its `AGENTS.md` or its agent's settings? | The agent moves it to `docs/previous/`, carries over what still holds and tells the person; the script never touches it |
