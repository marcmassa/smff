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

A file under `drafts/` is a record in progress, and never counts. It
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
measurements must be finite and non-negative. Supported CLIs are those
of [compatibility.md](../compatibility.md).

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

No command reads a report: `pilot-validate` and `release-readiness` were retired. Who maintains SMFF reads it, against
[the list for a stable version](../maintenance.md#before-a-stable-version). A synthetic report such as `example-synthetic.json` never counts, nor does a
deliberate lie about consent, who reviewed it or what ran show in it: review the history of the file too.
