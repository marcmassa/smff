# Trusted review: evidence so far

What was seen of the job that [docs/trusted-review.md](../../docs/trusted-review.md) describes, in this repository.

Recorded 2026-11-16 against the repository of this framework on GitHub.

| What | How | Result |
|---|---|---|
| Real provider data and real fetch | `trusted_verify.py --trusted-ci` run from a scratch clone with a repository-mode policy, the CI environment set by hand, against pull request #4 | Context accepted; pull request and reviews read from the REST API; `refs/pull/4/head` fetched and equal to the API head; rejected because no allowed reviewer other than the author had approved the head |
| Stale head, rejected token, missing pull request | Same setup, one input changed each time | `rejected`, `provider-unavailable` (HTTP 401), `provider-unavailable` (HTTP 404); the token never appears in output |
| No token, not in GitHub Actions | Same setup | `missing-trusted-context`, exit 2 |
| Workflow source | Draft pull request #5 opened against a non-default base branch that carries the workflow | GitHub did not start the workflow: `pull_request_target` uses the default branch's file only |
| First run in GitHub Actions | Pull request #6 against `main`, run 43827430983 | Triggered by `pull_request_target`; token permissions were `Contents: read`, `Metadata: read`, `PullRequests: read`; the job checked out the `main` commit `295d138`, not the pull request commit `997e14c`; the check `harness-sdd trusted review` is attached to the pull request; result `not-required`, because this repository has no repository-mode policy |

Not yet observed:

- A rejection or a verification inside GitHub Actions: the one observed run
  ended at `not-required`, before any provider call.
- The `provider-verified` result with real data. It needs an approving review
  from an allowed reviewer who is not the pull request author, so a second
  account.
- How a ruleset binds the required check to this workflow.

The setup that produced the first three rows is not the trusted job: the
environment was set by a person. It shows that the code handles real provider
responses. The privilege boundary in Actions (read-only token, trusted base
checkout) is shown by the run on pull request #6.
