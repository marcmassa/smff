# Flow telemetry (opt-in)

The harness can send small events to PostHog so a team can see where its spec → build → review → delivery
flow loses time. It is **off by default**, never blocks or slows a command, never fails a command, and
never sends code, paths, prompts, feature titles, or people's names or emails.

## Enable

1. Add the key to `.agents/agentic.json` (all inner fields optional):

   ```json
   "telemetry": {"posthog": {"host": "https://eu.i.posthog.com", "token_env": "POSTHOG_API_KEY", "project_label": "my-project"}}
   ```

2. Export the project API key in the variable named by `token_env` (default `POSTHOG_API_KEY`).

Telemetry is on only when the `telemetry.posthog` key exists, that variable is non-empty, and
`HARNESS_TELEMETRY` is not `off`. Host: `host`, else `POSTHOG_HOST`, else `https://us.i.posthog.com`.
Events go to `POST {host}/i/v0/e/` with a 3 s timeout, from a detached process; errors are swallowed.
`HARNESS_TELEMETRY_SYNC=1` sends inline (used by tests).

## Events

| Event | Where | Properties |
|---|---|---|
| `harness feature transitioned` | `workflow-transition`, on success | `feature_id`, `from_status`, `to_status` |
| `harness phase checked` | each `next-phase` | `feature_id`, `phase` (1-based), `phases`, `verdict` (`build`, `checks_failed`, `done`), `failed_checks` (check ids only) |
| `harness checks finished` | a real `check.sh` run (once, also under `--quiet`) | `result`, `exit_code`, `duration_s`, `mode` (`full`, `spec_only`, `py_only`, `ts_only`, `go_only`), `fresh`, and under `--quiet` `passed`, `failed` |
| `harness review recorded` | `./.agents/bootstrap.sh emit "review recorded" ...` from `/done` | `feature_id`, `round`, `majors`, `minors` |

Any other name works with `./.agents/bootstrap.sh emit <name> [--feature-id ID] [--prop k=v ...]` (name
`^[a-z][a-z ]{1,40}$`, sent as `harness <name>`; an invalid name exits 2).

Every event also carries `harness_agent`, `harness_version`, `harness_project` (only if `project_label` is
set), `$lib: "harness-sdd"` and person properties `$set: {"tooling": "agent-factory", "agent": <agent>,
"$internal_or_test_user": true}`.

## Never sent

Code, file paths, prompts, command output, feature titles or names, people's names or emails.
Property guard: keys match `^[a-z][a-z0-9_]{0,40}$`; values are int, float, bool, or a string of at most
64 characters matching `^[A-Za-z0-9_.:+ -]*$` (no `/`, so no paths), or a list of at most 20 such strings.
Anything else is dropped silently.

## Several agents in one PostHog project

- `harness_agent`: `HARNESS_AGENT`, else `claude-code` (`CLAUDECODE`), `codex` (any `CODEX_*`), `gemini`
  (`GEMINI_CLI`), else `unknown`.
- `distinct_id`: `HARNESS_TELEMETRY_DISTINCT_ID`, else `<agent>-factory`.
- Person property `tooling = agent-factory`, plus `$internal_or_test_user = true`, which PostHog's default
  "Internal / Test users" cohort keys on, so "filter test accounts" hides agent tooling from product
  analytics. If your project's cohort is custom, add the criterion `tooling = agent-factory` to it.

## Pairing with PostHog's Claude Code session-capture plugin

Set `POSTHOG_LLMA_CC_ENABLED=true`, `POSTHOG_LLMA_PRIVACY_MODE=true` (mandatory: no code or prompts leave),
`POSTHOG_LLMA_DISTINCT_ID=claude-code-factory` (the same person as the harness events), and `POSTHOG_HOST`
for the EU cloud.
