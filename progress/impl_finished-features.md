- Keep one `feature_list.json` at the Git root.
- Treat it as a workflow record with individually authored entries.
- Apply 20,000 bytes to each entry and separately to the rest of the file.
- Use the same rule for staged blobs, CI candidates and the tracked-file test.
- Export/update the hook. Keep the seed, brief and core unchanged.

Approved by the owner on 2026-12-27: the 20,000 bytes are counted for each feature of the list, and not for the whole file.

## Comparison (progress/backlog:29)

25 entries, 22 done, 19,323 B (677 free). A short pending item fits (+187). Cloning the last done item with fresh ID/name adds 892, reaching 20,215. Core 5,898/5,900 lines, 282,181 B (test_modules_core:272).

- **A.** Archive in progress/. Live 3,175 + archive 16,171 (20,631 after five more), or 22 files totalling 14,838. Per-ID files avoid archive append conflicts but the live list can still fill. Merge old and new formats on read in each worktree. Reject duplicate IDs and reconcile delete/edit conflicts on reopen. Moving the team journal and rollback alone (workflow_io:94-153, workflow_updates:241-280) to core adds 100 lines/4,942 B, 98 over before adapting atomic writes. Missing history breaks counts, dependencies, proofs, approvals and hook recovery. Git readers need both layouts.
- **B.** Skip the path in both guards (+64 B, 0 core). Arbitrary prose passes. See FEAT-010 requirements:162 and .githooks/README:38.
- **C.** Check per entry. Hook +46 lines/1,838 B, tests +28/1,707, 0 core. Largest row 1,440 B, metadata 343 B. Require unique keys and IDs, nonblank string id/name/status. Count raw UTF-8. Charge commas and indents to the next row. Malformed lists and nested paths stay capped. Minifying buys time only (16,314, workflow_store:45 expands it).

B/C keep local locks and panel branch precedence. No migration. Update hooks in each checkout. `git merge-file` joined separate edits. Same-site appends conflicted. Retain both IDs. All options preserve requirements/design and checkbox-normalized task hashes (approval:11,29). A must retain bindings in progress/ to preserve code proofs. Without team, workflow-check verifies active approvals and closure for done entries marked proofs.

## Trial

Failed first, then passed (27,270 B staged, 20,000 B row, 22,074 B tracked fixture). Passed 9 hook + 10 docs tests, 36 size probes and candidate trees. In memory 10/10 approvals still matched. At 1,000 entries (889,023 B) brief grew from 2,510 to 2,513 B (counts only). Parsing still reads it all. Panel caps 5,000 entries/8 MB. No commits, CI, multi-worktree run or upgrade. `nice` denied priority changes. Retried at background QoS.

## Shared map (.agents/lib, .py implicit, * writes or requests writes)

- `workflow_` store:17,49,55\* state:19,65\*,87\* ops:62,90\*,99,133\*,140\*,160,175\*,188,199,210 io:70,95,145\*,150\* updates:36,185,278\* commands:16,56\* cli:30,41,48\*,64\*,86\*,91 check:37,58,62 managed:194,214,243. workflow:37,52,88,121 handoffs:54 ownership:98,148 team_policy:156 classification:33 trusted_candidate:54,57 trusted_verify:167 proofs:242 safe_fs:191
- session_brief:79,226 work_brief:37,331 build_loop:61 impl_log:144 spec_check:57,90 spec_paths:109,122 spec_migrate:51,160,169\*,249\*,263,342 spec_scope:24 spec_links:92 continuous:118 pending:61,80 create_files:265,299\* order_new:28\*,102,130\* order_left:48,108,200 orders:99
- Paths. proof_code:58 git_candidate:6 trace:74,280 verify:52 release:29 order_files:14 install_record:14
- `panel_` files:18,108 features:34,71,99 read:72,144,202,220 git:333 decide:86,224,289,303 actions:62-63\* orders:40,131 look:186,188. Views model:47 projects:201 documents:91 measures:155 swarm:179. .agents/panel JS projects:35,166 read:49,93 line:122 place:26 act-decide:20 agents:61
- check.sh:20 checks/workflow.sh:4,14,57 checks/agents.sh:108 bootstrap-lifecycle.sh:42,60 hooks/on-spec-created_validate.sh:9 .agents/harness/harness.sh:94
- Dispatch .agents/bootstrap.sh:154,191,193,235,239,250,285,293,299,314,323. adapters/_common/render_export:38\* render_init_apply:81,111. .githooks/pre-commit:7 token_limit.py:59,129 .github/workflows/ci.yml:28

### Docs (.md)

AGENTS:16,25,36,40,50 DESIGN:107,131,155 CONTRIBUTING:25 specs/README:38 specs/templates/requirements:3 .agents/INSTALL:167,219 agentic.json:36,46,67,108,124 commands/approve:7,13,27 done:10,17,60,83 implement:7,11 spec:13,24,32 status:11 harness/CONVENTION:8 ROUTING:19 workflows:9,53 subagents/{architect-qa,harness,spec-author}/SUBAGENT:13,26,15+21. docs/compatibility:152,154 factory:59,70 framework-overview:24,50 framework-workflow:9,23,167 maintenance:24,136,252 orders:91 panel:65 quality-checks:158,176 sdd:21,34,39,180,198 trusted-review:52,63 workflow-contract:22,105,232,282,287

### Tests (tests/, .py)

Fixtures create_support:94 orders_new_support:10 orders_panel:23 panel_decisions:81 panel_support:97 proofs_support:107 workflow_support:90.

`test_` files (one anchor each, expand with `git grep -ni feature_list -- tests docs specs .agents`).
activity:65 activity_file:126 create_finish:38 create_steps:247 digest_flow:25 events:85 evidence_gate:209 export_texts:59 impl_log:62 init_apply:201 install:55 install_complete:123 install_e2e:218 install_existing:240 inventory:95 m5_e2e:123 modules:225 modules_core:100 modules_policy:60 orders_left:88 orders_new:109 orders_record:125 orders_spec:25 ownership:21 panel_create_page:38 panel_decide:55 panel_look:226 panel_ordered:28 panel_orders:219 panel_read:117 panel_recorded:38 panel_safe:37 panel_server:142 portable_template.sh:175 proofs_end:190 proofs_gates:251 proofs_received:108 proofs_runs:55 proofs_shown:50 proofs_start:235 report_answers:229 review_attestation:45 session_brief:39 spec_dir_gates:103 spec_dir_links:41 spec_dir_scope:52 spec_dirs:108 staged_checks:229 telemetry:56 token_limit:114 trace:30 update:21 work_brief:80 workflow_characterization:33 workflow_characterization_team:102 workflow_classification:14 workflow_commands:73 workflow_recovery:37 workflow_safety:81 workflow_state:14 docs_contract:34 m1_token_revisions:16
