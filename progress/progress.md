# Progress Log

Append-only chronological log of project progress.

## Entry Format

```
{YYYY-MM-DD} | {type} | {brief title} | {affected files} | {next step}
```

Types: `feat`, `fix`, `refactor`, `chore`, `test`, `docs`, `hardening`, `migration`

Newest first. Older entries, up to 2026-11-09: `progress/archive/progress-20261223.md`.

2026-12-26 | feature | FEAT-020 closing with evidence: a start needs an approval, and `done` its checks, its review and the main line | proof_*.py, proofs.py, integrate.py, workflow_cli.py, the commands and workflow-contract.md | the core is full: 5,900 lines of 5,900
2026-12-26 | fix | A test of who waits for an answer no longer fails when the killed command was starting git | test_report_answers.py | —
2026-12-26 | docs | The panel, its measures and the orders are used from the copy of SMFF and not installed in each project (758 KB less) | INSTALL.md, init.md, framework-overview.md, README.md | —
2026-12-26 | feat | FEAT-018 find and add from the panel projects that exist: `panel --look`, `--find` with limits, adding and taking out on the page | panel_look.py, panel_add.py, panel_list.py, add.js | FEAT-020 (closing with evidence)
2026-12-25 | feat | FEAT-014 decide and give orders from the panel: update, modules, approve, start, verify, orders to agents, new features, answers | module `panel`, new modules `orders` and `measures`, update-* | FEAT-018 (add projects that exist)
2026-12-23 | fix | The path of a project reaches Python as an argument and never inside its code: a folder with a quote broke `init` and the renders, and a crafted name could run; `add-hook` refuses an event that is not a name and keeps its description in one line; a missing example of a hook is written again | bootstrap-configuration.sh, bootstrap-content.sh, bootstrap-extensions.sh, bootstrap-lifecycle.sh | none
2026-12-23 | fix | Independent review of `fix/exportable`: an older Python is said after an edit and is not an error; a checkout without its whole history calls no project newer; a different project is `from another version`, with no claim about its age | bootstrap.sh, check.sh, panel_framework.py, text.js | the minor findings are in the backlog
2026-12-23 | fix | The steps that an agent had to guess are written: when to make the branch, commit and integrate, and where the records are with worktrees | implement.md, done.md, factory.md | none
2026-12-23 | fix | The texts said that the transition validates the approval and that every gate fails closed; they say what is true today | approve.md, README.md, workflow-contract.md, sdd.md | the owner decides whether the approval is demanded
2026-12-23 | fix | The suggested unit tests for Rust failed in a package with only a binary | continuous.py | none
2026-12-23 | fix | The panel said that a project was behind when it was newer: one with files that main never had is now from another version | panel_framework.py, text.js, projects.js | offering an update looks at the state behind (feat/panel-actions)
2026-12-23 | fix | Before its first commit a branch was said to be merged into main; its uncommitted work counts now | trace.py | none
2026-12-23 | fix | The texts of a project named the repository, the features and the tests of SMFF, some in Spanish, and a form that nobody read; a test on an export looks for dead links and those names | trusted-review.md, sdd.md, compatibility.md, framework-*.md, harness.sh, test_export_texts.py | harness.sh routes to roles that no longer exist (backlog)
2026-12-23 | fix | The plan of an install did not see Rust, nor a stack one folder down, and Python 3.9 offered roles for folders that do not exist and then failed in a render; now 3.10 is asked for by bootstrap.sh and check.sh | agentic.json, render_init_apply.py, render_core.py, bootstrap.sh, check.sh | none
2026-12-23 | fix | Git did not ignore what SMFF generates for Cursor, though the documents say so; only those files are ignored, and the other CLIs were right | .gitignore | existing projects add the two lines to their .gitignore by hand
2026-12-23 | fix | With SMFF's hook on, the first commit of a project failed for the record that SMFF writes; the hook lets it in only as SMFF writes it, and the install page explains the hook and how to bring its branch to main | token_limit.py, INSTALL.md | none
2026-12-23 | fix | A test of the events failed on a busy computer, because its checks waited for the turn of every project | test_telemetry.py, test_events.py | none
2026-12-23 | fix | The suites read the settings of the person: with four projects in their panel, the check of SMFF failed. Each suite runs in a home and a temporary folder of its own | isolated.sh, run-suites.sh, m1_support.py, panel_support.py | none
2026-12-22 | feat | FEAT-013 a local panel that shows every project that uses SMFF and changes none; the package selectors moved to `pace` and the command `emit` to `insight` | docs/panel.md, panel*.py, .agents/panel/, optional.py, affected.py, emit.py | FEAT-014, acting from the panel; the suggested `cargo test --lib --bins` fails in a package with only a binary (backlog)
2026-12-22 | feat | FEAT-016 checks in two stages, side by side: a plan in the manifest, cores and memory shared out; a real project went from 232 to 122 s | check_plan.py, check_groups.py, check_pace.py, check-plan.md | split the longest check of that project with `parts`
2026-12-22 | fix | The install page told Codex to type a command it does not have; `init --plan` sees `.codex/`; `[]` is not "no tests" (found by a trial with Codex) | INSTALL.md, render_init_apply.py | a skill that starts each workflow in Codex (backlog)
2026-12-22 | fix | Render CLI files by atomic replacement so open readers keep the previous version | render_core.py, test_install_record.py | independent review before integration
2026-12-22 | fix | Git ignored the record of the installation, so a clone could not be updated | .gitignore, quality.py, render_record.py, INSTALL.md | prune by the record of generated files (backlog)
2026-12-22 | fix | The suites ran in fixed lanes, 29 of 35 one after another; now each lane takes the next one | run-suites.sh, test_check_memory.py, quality-checks.md | checks of a project in two stages (FEAT-016, spec)
2026-12-21 | feat | FEAT-012 agent-led install: one page, `.agents/INSTALL.md`, from which the person's agent installs SMFF | INSTALL.md, render_install.py, render_record.py, pending.py | the record `installed.json` in Git and the prune by record (backlog)
2026-12-21 | fix | A render leaves a role or command of the team that speaks of generated files | render_core.py | prune by the record of generated files when FEAT-012 is on main (backlog)
2026-12-21 | fix | A render leaves the team's files in the folder of an unused role | render_scaffold.py, inventory.py, checks/agents.sh | version `.harness/installed.json` in new projects (backlog)
2026-12-26 | fix | Classify marked review copies separately in project search | work_brief.py, panel_look.py, test_panel_search.py | Review on fix/panel-loose-ends
2026-12-26 | fix | Count hidden text in approvals without flagging emoji sequences | panel_documents.py, test_panel_decide.py | Review on fix/panel-loose-ends
2026-12-26 | fix | Resolve listed project links in a time-limited child process | panel_list.py, test_panel_list.py | Review on fix/panel-loose-ends
2026-12-26 | fix | Name changed projects before confirming a batch update again | act.js, test_panel_sheet.py | Review on fix/panel-loose-ends
2026-12-24 | fix | Keep delivery work in next-phase | .agents/lib/work_brief.py, tests/test_work_brief.py | Review on fix/loose-ends
2026-12-24 | fix | Publish complete roles and manifest during init | render_core.py, render_init_apply.py, render_scaffold.py, tests/test_init_files.py, tests/test_init_apply.sh | Review on fix/loose-ends
2026-12-24 | fix | Restrict init proposals to project files | render.py, render_core.py, render_init_apply.py, tests/test_init_files.py | Review on fix/loose-ends
2026-12-24 | fix | Quote the feature and worktree in the Claude workflow | implement-phases.js, tests/test_command_values.py, tests/test_capability_matrix.sh | Review on fix/loose-ends
2026-12-24 | fix | Encode command descriptions as TOML strings | render_core.py, gemini-commands/_template.toml.tmpl, tests/test_command_values.py | Review on fix/loose-ends
2026-12-26 | fix | The mark of a review copy is in .harness/, where Git and the proofs work as before, and counts only for a project that is there | work_brief.py, panel_look.py, test_panel_search.py, test_staged_checks.py | Review on fix/panel-codex
2026-12-26 | fix | A wide or a thin space in a spec is not counted as a hidden character | panel_documents.py, test_panel_decide.py | Review on fix/panel-codex
2026-12-26 | fix | The links of the listed projects are asked for once a minute or with another list, and not at each refresh | panel_list.py, test_panel_list.py | Review on fix/panel-codex
2026-12-26 | fix | Another path in Add projects takes away what was found and chosen, and a late answer of the one before is dropped | add.js, test_panel_adding.py | Review on fix/panel-codex
2026-12-26 | fix | Agents: the role says what an agent does when nothing was handed out, and its feature is under it | panel_swarm.py, agents.js, now.css, test_panel_swarm.py, test_panel_team.py | Review on fix/panel-codex
2026-12-27 | fix | Agents says first what each one does, and two orders that begin the same are told apart | agents.js, now.css, panel_files.py, panel_swarm.py, order_shown.py, orders.js, panel_page.py, test_panel_told.py | Review on fix/agents-say-what
2026-12-27 | fix | Agents: each turn has the order that began it, an order that ended is not at work, a row that moves keeps the focus, and Ctrl-C is never lost | agents.js, draw.js, panel_orders.py, panel_files.py, panel_swarm.py, panel.py, panel_page.py, test_panel_told.py | Merge of fix/agents-say-what
2026-12-30 | feat | FEAT-027: the map of each project, what each agent does, and movement in the page of the panel | rs/map, rs/panel, rs/log, .agents/panel, docs/panel.md | Updates from the panel (fix/panel-updates), then FEAT-028
2026-12-30 | fix | Dense maps meet the two-second budget of FEAT-027 R9 with 5,000 files | rs/map/src/{shape,places}.rs, rs/map/tests/{maps,unit/shape}.rs | Check the map and panel suites on integration
2026-12-31 | fix | Run Clippy on edited Rust packages in SMFF | rs/checks, rs/pace, tests/bun/rs-checks.test.js, docs/quality-checks.md | Review the local Codex hook if it still uses CLAUDE_PROJECT_DIR
2026-12-31 | fix | Start long CI suites early across two and four parts | tests/run-suites.sh, tests/bun/zones.test.js | Compare both platforms after the next full run
2026-12-31 | feat | FEAT-028: the production chain of each feature in Line: steps, waits, what is not recorded and what comes next | rs/chain, rs/panel, rs/briefs, rs/factory, .agents/panel, docs/panel.md | Publish main, then FEAT-031 and FEAT-029
2026-12-31 | fix | Run the six movement tests on both CI systems and pause transitions when Chrome reports them ready | tests/test_rs_page.sh, tests/bun/rs-page-move.test.js, tests/bun/zones.test.js | Check the next GitHub run after review
2026-12-31 | feat | FEAT-031: what agents and copies of the work take, in Agents, and how to free it | rs/room, rs/log, rs/panel, .agents/room, .agents/panel, docs/room.md | A fix for the order of the list, and FEAT-029
2026-12-31 | fix | End pending browser calls when Chrome disconnects | tests/bun/rs-page.js, tests/bun/rs-page-server.test.js | Check the next CI log for a named command
2026-12-31 | fix | Order copies by space freed, recognise Cargo metadata and resume scans per project | rs/room, rs/panel, .agents/room, tests/bun, docs/room.md | Review fix/room-list and decide how to recognise generated files in out/
2026-12-31 | fix | Check generated panel source against the installed build before cleanup | rs/room, rs/base, rs/panel, rs/smff, docs/room.md | Review fix/room-list
2026-12-31 | fix | Group sessions by CLI and recognise other writers of session events | rs/panel, .agents/panel/agents.js, tests/bun/rs-page-agents.test.js, docs/telemetry.md | Review the project hooks in Codex
2026-12-31 | fix | Keep session resources and task titles with the originating CLI and project | rs/log, rs/room, rs/panel, .agents/panel, .agents/room, tests/bun, docs | Review fix/agent-cli and verify live Codex events
2026-12-31 | check | Verified the trusted Codex hooks and live session resources in Agents | fix/agent-cli | Ready for review
2026-12-31 | spec | FEAT-030 reached spec_ready with 22 requirements, 18 build phases and closure | specs/FEAT-030-chain-actions, feature_list.json, progress | Claude reviews before the owner decides
2026-12-31 | spec | FEAT-030 revised to 18 requirements, 24 tasks and 85,000 optional module bytes | specs/FEAT-030-chain-actions, feature_list.json, progress | Claude reviews the reduced scope
2026-12-31 | fix | Skip FIFO inputs before the hook starts Rust | .agents/bootstrap.sh, tests/bun/rs-on-agent.test.js | Claude reviews fix/hook-hang
2026-12-31 | fix | Accept spaces in folder arguments attached to panel options | rs/panel/src/arguments.rs, rs/panel/tests/unit/arguments.rs | Review fix/first-install
2026-12-31 | perf | one map lookup per root per agents response | rs/panel/src/given.rs, tests/bun/rs-panel-map.test.js | Claude reviews fix/panel-weight
2026-12-31 | refactor | share lock opening and module checks | rs/kernel | Claude reviews fix/kernel-room
2026-12-31 | feat | FEAT-029: to work with an agent from the panel, live, with Claude Code and Codex | rs/talk, rs/held, rs/panel, .agents/talk, .agents/panel, docs/talk.md | FEAT-030, that Codex builds
2026-12-31 | fix | The state of main in Projects counts merges verified by zones and leaves out refused ones | rs/panel, .agents/panel, tests/bun/rs-page.test.js, tests/bun.sh | Join and publish
2026-12-31 | fix | Reclaim verified programs older than 14 days only with a complete owner inventory | rs/build.sh, rs/smff, tests/bun/rs-build.test.js, docs/framework-overview.md | Review fix/old-programs
