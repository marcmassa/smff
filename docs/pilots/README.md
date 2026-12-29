# Pilot reports

Version 1.0 needs a reviewed report from one real small-team pilot, and a list
of the contexts that no real pilot covered. A pilot is the framework used on
real work by real people, not a test.

| Context | Who | Needed for 1.0 | Report |
|---|---|---|---|
| `small-team` | At least one human and one agent | Yes | Draft, 4 of 6 exercises, consent given: [drafts/small-team-app.json](drafts/small-team-app.json). An earlier one stopped at 1 of 6: [drafts/small-team-extension.json](drafts/small-team-extension.json) |
| `team` | At least two humans using, themselves, at least two supported CLIs | No: accepted, and a limit of the release until one exists | Not started |
| `one-cli-team` | At least two humans, each naming the same supported CLI | No, the same | Not started |
| `several-computers` | At least one human, with one project on two computers or more; the report says how many in `computers` | No, the same | Not started |

Two agent CLIs directed by one person are not a `team` pilot; what they did here is
in [two-tools-one-person.md](two-tools-one-person.md), in totals. One person may
take part in several contexts, but the reports must describe different work. A
pilot starts when its human participants agree to take part; no `team` pilot
owner has been identified.

A file under `drafts/` is a record in progress. `pilot-validate` reads the file you name, even in `drafts/`.
The readiness command skips that folder, so a draft never counts. It
becomes a report when its exercises are done, a participant has reviewed it,
and it is moved up to this folder.

## What a pilot covers

Each pilot carries out, and reports on, six exercises: installation, one
approved change, a code review, a handoff, an upgrade, and a recovery. It
records a baseline from before the framework, and five measurements:
onboarding time, time waiting for approval, rework, defects found after
closing, and false blocks. It lists every issue left unresolved.

Use calendar dates in `YYYY-MM-DD` form. Minutes may include fractions.
Rework, post-close defects and false blocks are integer counts. All five
measurements must be finite and non-negative. Supported CLIs are the adapters
in `.agents/schemas/capabilities.json`.

Record only those aggregates. Do not put source code, secrets, or personal
names in a report: participants are named by role. The measurements describe
the framework, and are not used to compare people or agents.

A pilot may begin on an earlier version, and has to end on the one that is
published. Its last approved change, its last upgrade and its recovery say in
`framework_version` with which version they were done. If one of the three was on
another version, the report does not count for that release.
Use three numbers in `MAJOR.MINOR.PATCH` form for every framework version.
For example, `1.0.0` is valid. Both `v1.0.0` and `1.0.0-rc.1` are rejected.

## Writing a report

1. Copy `example-synthetic.json` to `docs/pilots/<pilot-id>.json`.
2. Set `"kind": "real"` and replace every value with what happened.
3. A human who took part reviews it and fills in `reviewed`, `reviewer_role`
   and `evidence_ref` under `human_review`. The role must match that of a
   consenting human in `participants`.
4. Validate it:

```bash
./.agents/bootstrap.sh pilot-validate docs/pilots/<pilot-id>.json
```

`pilot-validate` checks the report's structure. Only `release-readiness`
checks whether the exercises count for a particular version. A synthetic
report such as `example-synthetic.json` never counts.

## Release readiness

```bash
./.agents/bootstrap.sh release-readiness 1.0.0
```

The command reads the repository and lists what is missing. It needs the
milestone tasks T1 to T27 checked, `framework_version` equal to the version asked for, CI
evidence for the candidate revision in `releases/<version>/ci.json`, a current
compatibility matrix, a real report for each context of `required_contexts`, and
no open release-blocking defect in `releases/<version>/defects.json`. A blocker that a
real report leaves unresolved also stops it, and so do changes that are not committed, except in the evidence files. The
contracts are in `.agents/schemas/release-evidence.json`.

Each line `limits` of its answer is a context that no real pilot of this version covered, needed
for the release or not. It stops nothing by itself: `ready` with a limit means
that the release was not tried there.

The register of defects has to exist, with `[]` when there is none. Give each
defect a text summary and each resolved defect a text disposition. An open
defect stops the release by its category or by the severity `blocker`. Record
a severity for category `other`. The allowed severities are `blocker`, `major`
and `minor`.

These checks catch mistakes in handwritten records. They cannot detect a
deliberate lie about consent, who reviewed the report or what ran. Review
the register's history for deleted or downgraded defects before a release.

The mandatory suite may run on hosted CI or on computers of the maintainer.
`ci.json` says, for each combination, its result and where it ran:

```json
{
  "revision": "<full commit id>",
  "run_reference": "<the run or its log>",
  "results": {"ubuntu-latest/3.10": "success"},
  "ran_on": {
    "ubuntu-latest/3.10": {"where": "maintainer", "system": "Ubuntu 24.04", "architecture": "arm64"}
  }
}
```

`where` is `hosted` or `maintainer`. `system` begins with `Ubuntu` or `macOS`, as
its combination. Both objects need the four combinations. A person writes this
file, and nothing compares it with the run: `run_reference` lets a reviewer do it.

It never publishes. `ready` means the evidence is complete; tagging,
packaging, and announcing remain separate steps that need the maintainer's
explicit authorization.
