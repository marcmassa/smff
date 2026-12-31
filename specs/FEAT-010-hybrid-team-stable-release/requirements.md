# Requirements — Hybrid team stable release

> FEAT-010 · 2026-11-09 · Status: spec_ready, pending human approval.
> Audience: maintainers, human reviewers, and implementing agents.
> Decision: approve one sequential initiative taking the framework from its
> current template baseline to an evidenced stable 1.0 release.
> Syntax: strict EARS; each R has one SHALL obligation.

## Context and goals

The canonical manifest, deterministic adapters, SDD documents, and lifecycle
hooks already exist. The review found a broken profile command, an error hidden
by a test, permissive quality checks, and documentation promising enforcement
that is not implemented. Approval, review and release evidence need
explicit contracts. The staged-file token hook is completed maintenance and
is a regression dependency, not unfinished work in this initiative.

Deliver reliable bootstrap and validation, proportionate human/AI governance,
verifiable approval and evidence, safe handoffs, maintainable distribution,
and real pilot evidence before calling the product stable.

## Scope boundaries

- Keep the framework local-first, Git-based and CLI-agnostic, in Bash and Rust
  with approved crates. A project needs Bash, Git 2.38 or later and the program
  of SMFF, which each computer has once. Without the program every command and
  every check stops with exit 2 and says how to get it. No hosted
  orchestration service or agent identity provider.
- Automate evidence completeness; humans assess its adequacy.
- Preserve the six adapter entry points without claiming identical capabilities.
- Do not modify an adopted project's workflow or discard template scaffolds
  merely to initialize this framework's own development repository.
- FEAT-009 is retired: `.agents/INSTALL.md` installs SMFF for any CLI. Native
  plugin packaging would need a new spec; it is not implicitly authorized.
- Native marketplace publication is optional for 1.0; portable distribution is
  mandatory. Actual publication needs the maintainer's explicit release action.

## M1 — Reliable base

### R1 — Profile reliability (Retired)
Retired. `profile` answers "was retired". `init` alone says the state of the
setup, and `brief` that of the work.

### R2 — Detection errors remain visible (Unwanted)
IF stack detection in a test raises an unexpected error, THEN the test SHALL
fail with an actionable diagnostic instead of treating the stack as absent.

### R3 — Mandatory failures block (Unwanted)
IF a mandatory configured check fails or its required executable is missing,
THEN check.sh SHALL return nonzero.

### R4 — Explicit check outcomes (Ubiquitous)
The verification gateway SHALL report each selected check as PASS, FAIL, or
SKIP with a reason, distinguishing required checks from optional checks.

### R5 — Reproducible lifecycle (Event)
WHEN the exported template is bootstrapped, initialized, rendered twice,
validated, and cleaned in an isolated fixture, the integration suite SHALL
verify preserved user files and deterministic framework output.

### R6 — CI baseline (Ubiquitous)
The CI configuration SHALL execute every registered suite once on Ubuntu and
once on macOS, with Rust and bun, including the tests of the hook that limits
the size of a staged file.

## M2 — Human/AI operating contract

### R7 — Explicit authority (Retired)
Retired. An active `team_policy` is refused by the gates and by the update.
What only a person decides is in `AGENTS.md` §3 and in `CONTRIBUTING.md`,
"Releases".

### R8 — Proportionate workflow (Retired)
Retired. There are no light records. A feature with `"sdd": false` has no spec,
and ends with the same proofs.

### R9 — Full SDD protection (State)
WHILE a feature does not have `"sdd": false` and the gate `approval` is on, as
it is by default, the workflow SHALL require the recorded approval of its
requirements and design by a person before implementation.

### R10 — A waived review is accountable (Event)
WHEN a person waives a review, the workflow SHALL record who waived it, the
reason and where they said it.

## M3 — Verifiable SDD

### R11 — State machine (Event)
WHEN a supported command requests a state transition, the shared workflow
validator SHALL reject transitions whose prerequisites are not met.

### R12 — Versioned approval (Event)
WHEN full SDD approval is recorded, the approval record SHALL bind the
review decision to a deterministic digest of requirements.md and design.md.

### R13 — Stale approval (Unwanted)
IF approved requirements or design change, THEN implementation and completion
validation SHALL fail until a new approval is recorded.

### R14 — Task progress remains mutable (Event)
WHEN only task completion markers change, approval validation SHALL preserve
the existing requirements/design approval.

### R15 — Approval trust boundary (Retired)
Retired. `trusted-review.yml` and its code are deleted. A name is declared, not
authenticated. Who needs proof uses a rule of the server that asks for an
approved pull request.

### R16 — A requirement without a test is named (Event)
WHEN `trace` runs for a feature, it SHALL name each declared requirement
without a test found by name or a reference written by hand.

### R17 — Closing gate (Event)
WHEN completion is requested, the workflow SHALL refuse a feature with an
unfinished task or without the proof of any gate that is on: a whole run of the
checks that passed on the code of the main line, a review approved or waived
for the code that was delivered, and the main line having received it.

## M4 — Shared work and recovery

### R18 — Work ownership (Retired)
Retired. `progress/work/` is no longer written, and a record there is refused.

### R19 — Conflicting work claims (Retired)
Retired. There are no claims. One branch for each feature.

### R20 — Handoff completeness (Retired)
Retired. `workflow-handoff` was retired. `docs/workflow-contract.md` says to
write `progress/current.md`.

### R21 — Controlled recovery (Retired)
Retired. No claims, so nothing to reassign.

### R22 — Who is believed (Ubiquitous)
The workflow contract SHALL distinguish the policy of the project, approved
specs, data from outside and proposals of agents.

## M5 — Distribution and maintenance

### R23 — Versioned formats (Ubiquitous)
The framework SHALL declare its release version, the format versions of the
manifest and of the inventory, and the ranges that it supports.

### R24 — Safe updates (Event)
WHEN a framework update is planned, the updater SHALL produce a non-mutating
per-file add/replace/conflict/remove plan based on the installed inventory.

### R25 — Transactional update (Event)
WHEN a reviewed update plan is applied, the updater SHALL preserve user-owned
and modified files through conflict handling and a recoverable backup.

### R26 — Narrow ownership (Ubiquitous)
Generation, update, cleanup and removal SHALL target the files that SMFF
recorded as its own rather than treating complete tool configuration
directories as framework-owned.

### R27 — Honest adapter capabilities (Ubiquitous)
The compatibility page SHALL state for each adapter its instructions, commands,
enforcement level, unsupported behavior, and what was not tried with the CLI
itself.

### R28 — Maintainable documentation (Ubiquitous)
The documentation SHALL provide a short navigation entry, contributor setup,
the workflow contract, maintenance instructions, the procedures to update and
go back, and who owns a release, without claiming unverified guarantees.

### R29 — File size regression (Unwanted)
IF a newly changed authored text file exceeds 20,000 bytes, THEN repository
validation SHALL reject it using the same estimation and exclusions as the
pre-commit hook.

## M6 — Demonstrated stable release

### R30 — Real pilot evidence (State)
WHILE a stable version is prepared, the list of `docs/maintenance.md` SHALL
require a report, reviewed by a person who took part, of one real small-team
pilot, covering installation, one approved change, review, a handoff written in
`progress/current.md`, update and recovery, with its measures and open issues,
and a published list of the contexts that no real pilot covered.

### R31 — Stable readiness (Event)
WHEN version 1.0 is proposed, the maintenance page SHALL give the list that the
owner goes through by hand on one commit: whole verification, macOS and Linux,
the program for each kind of computer, install, update and way back, the
compatibility page, the tests of each requirement, the pilot, what nobody
tried, and no open defect that stops the release.

### R32 — Publication authority (Event)
WHEN the owner has gone through the list, the public tag, any package and any
announcement SHALL wait for their explicit yes to the exact commit.

## Acceptance and verification map

Tests below are planned, not claimed as existing. Automated checks establish
structure and reproducibility; human review establishes policy adequacy and
pilot authenticity. Evidence for a non-software requirement is still explicit.

The tests of each requirement are in `releases/1.0.0/requirements.md`.
