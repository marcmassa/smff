# Harness SDD — Workflows

Predefined workflows for the most common tasks in a project using Harness Engineering + SDD.

---

## 0. Spec Driven Development (SDD) — Complete Feature

**Trigger:** "Implement feature [X]" (with `"sdd": true` in `feature_list.json`)

Each phase is a slash command; its steps are in `.agents/commands/<name>.md`. A
feature's status changes only through `./.agents/bootstrap.sh workflow-transition`,
which each command runs.

### Phase 0: Spec — `/spec` (`architect-qa`, or `spec-author` if declared)
1. Take the first `pending` feature with `"sdd": true` from `./.agents/bootstrap.sh brief`.
2. Write `specs/<ID>-<name>/{requirements,design,tasks}.md` (strict EARS; tasks cite R<n>).
3. Move it to `spec_ready` and **stop**: the human reviews the spec.

### Phase 1: Human gate — `/approve`
1. The human reads `specs/<ID>-<name>/{requirements,design,tasks}.md`.
2. If approved, `/approve` records it and moves the feature to `in_progress`. If changes are requested, fix and re-submit.

### Phase 2: Implementation — `/implement` (`implementer`)
1. Load the project skills whose description matches the work.
2. Execute `tasks.md` phase by phase, marking `[x]` on each `T<n>`, with at least one test per `R<n>`.
3. Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`.

### Phase 3: Review and close — `/done` (`architect-qa`, or `reviewer` if declared)
1. An independent review verifies traceability: each `R<n>` has a test, each test covers ≥1 `R<n>`.
2. `./check.sh` passes clean, then `/done` moves the feature to `done` and records it in `progress/`.

---

## 1. New Module / Component

**Trigger:** "Create [module/service/component] for [description]"

1. **Spec phase:**
   - If `sdd: true`: `architect-qa` (or `spec-author`, if declared) creates `requirements/design/tasks`.
   - If `sdd: false`: go directly to implementation.
2. **Implementation:**
   - Create the component following the project's structure conventions.
   - Add a README or docstring with inputs, outputs, and usage example.
3. **Validation:**
   - Run the project's linter and formatter (as configured in `check.sh`).
   - Run the project's type checker if applicable.
4. **Tests:**
   - Unit tests for the component's core logic.
   - Integration tests if the component has external dependencies.
5. **Close:**
   - `check.sh` green.
   - Update `feature_list.json`.

---

## 2. CI/CD Pipeline

**Trigger:** "Create CI/CD pipeline for [component]"

1. **Specification:**
   - Define triggers (push, PR, schedule).
   - Define stages (lint, build, test, deploy, smoke).
   - Define environments (dev, staging, prod).
2. **Implementation:**
   - Create `.github/workflows/` or `.gitlab-ci.yml` or `Jenkinsfile`.
   - Integrate `check.sh` as a quality gate.
3. **Validation:**
   - Run the pipeline dry-run.
   - Verify that secrets are correctly referenced.
4. **Close:**
   - `check.sh` green.
   - PR with human review.

---

## 3. Bug Fix

**Trigger:** "Fix bug in [component]"

1. **Reproduce (tester-agent):**
   - Write a test that reproduces the bug.
   - Confirm that the test fails.
2. **Fix (corresponding agent):**
   - Identify and fix the root cause.
3. **Verify (tester-agent):**
   - Confirm that the test passes.
   - Add related edge case tests.
4. **Review (quality-agent):**
   - Verify the fix does not introduce regressions.
   - `check.sh` green.

---

## 4. Security / Compliance

**Trigger:** "Audit [component] for [standard]"

1. **Analysis (security-reviewer):**
   - Scan with appropriate tools (e.g., bandit, semgrep, trivy, sonarqube — depending on stack).
   - Identify critical findings and classify by severity.
2. **Mitigation (implementer):**
   - Fix findings in the codebase.
   - Add security policies or guardrails.
   - Verify fixes do not break functionality.
3. **Validation (security-reviewer):**
   - Re-scan.
   - Confirm all critical findings are mitigated.
4. **Documentation:**
   - Record decisions in `progress/decisions.md`.

---

## Universal Pre-Commit Checklist

Before any commit:

```bash
# SDD + builds + tests + validations (via check.sh)
./check.sh

# No secrets accidentally staged
git diff --cached | grep -iE "password|secret|token|api_key|private_key"
```
