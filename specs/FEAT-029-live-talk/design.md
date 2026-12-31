# Design — To work with an agent from the panel, live

> Technical decisions of FEAT-029. What each CLI offers was read on 2026-12-30 in its help and its documentation: Claude Code 2.1.358 and
> Codex 0.179.0. The first task proves it with real, short talks, approved by the owner one by one.

## Summary

A process of SMFF stands between the page and the CLI: it starts it, reads what it says line by line, gives it what the person writes and
answers its questions of permission. It is the follower of the orders, with a way back.

## Affected Files

| File | Action | Reason |
|---|---|---|
| `rs/talk/` | create | the follower, the two CLIs, the questions, what is kept |
| `rs/held/`, from `rs/orders/` | create, move | what a talk shares with an order: the guard, the lock of the folder, the end of a group. `orders` is at its limit and only gets smaller |
| `rs/flow/` | modify | refuses a review with the name of a person inside a talk or an order (R6) |
| `rs/panel/src/` | modify | its actions, `/talk` and `/talks`, as those of the other modules |
| `.agents/talk/` | create | the talk, its questions and its texts |
| `.agents/panel/` | modify | the places where one begins (R1), "Waiting for you" (R7), and the talks that wait in Agents, from the same list (R14) |
| `.agents/schemas/modules.json`, `docs/talk.md`, `docs/panel.md`, `docs/orders.md` | create, modify | the module and what is new |

## Each CLI

| What is needed | Claude Code | Codex |
|---|---|---|
| To talk both ways | `-p --input-format stream-json --output-format stream-json --verbose --include-partial-messages` | `codex app-server`, by standard input and output |
| To ask the person | one hook given with `--settings`, and its requests in the same channel (`--permission-prompt-tool stdio`), below | its requests of approval, in the same channel |
| Nothing of the project | `--setting-sources user --strict-mcp-config` | its configuration without the project's; what it answers is checked |
| To go on later | `--session-id`, then `--resume`, with all of the above again | its thread, with all of the above again |
| To stop | `interrupt` in the same channel, which leaves the talk open; then SIGINT, 5 seconds, and the end of its group | `turn/interrupt`, and then the same |
| Never | `--dangerously-skip-permissions`, `bypassPermissions`, `acceptEdits`, `auto` | `danger-full-access`, `never`, `auto_review` |

The version and the help of the CLI are read before each talk, as with an order: one that lacks something is not used, and it is said.

## The gate

**Claude Code.** A request alone is not enough: the CLI makes it only when it was about to ask, so what a mode allows would pass unseen. So there are a hook, a rule and one way to answer:

1. `PreToolUse` for every tool, with `onFailure: "block"`: it refuses what the permission does not cover and lets pass what it covers. Its refusal wins over any rule. It never waits for the person.
2. `permissions.ask` for `Bash`, `PowerShell`, `Monitor`, `WebFetch` and `WebSearch`, and `disableAllHooks: false`: without the hook, the CLI asks all the same.
3. The request `can_use_tool`, in the channel of the talk, is what the person answers, also when it is a question with options. There is no `PermissionRequest` hook: the CLI
   asks both at once and the first answer wins, as was seen on 2026-12-31.

The hook has 10 seconds; the follower says no to a request at 30 minutes. **Codex:** `approvalsReviewer: "user"`, the policy `untrusted` and the sandbox are said at each start and turn, and the
talk does not begin if the server answers another thing. SMFF answers only `accept`, `decline` or `cancel`. The difference of a file is taken from the item that was seen before.

**The rules of the person in Codex** let commands run without asking, and nothing turns them off. With any, SMFF starts Codex with a folder of its own as `CODEX_HOME`, only for its owner:
it has links to the login, the settings and the sessions of the person, and no rules. The terminal keeps them, and can go on with the talk. Where the login is in the keyring of the
system, or the rules are of the computer, the talk does not begin and says why.

| Permission | Without asking | Asked |
|---|---|---|
| `read` | `Read`, `Grep`, `Glob` | nothing: what needs more is refused, and the person can change the permission |
| `write` | and to change files of its folder, but those of R6 | commands, other folders, the network |
| `checks` | and the commands of `quality_checks` as they were at the beginning | the rest |

- Under `write` and `checks`, SMFF gives the project's instructions (`AGENTS.md`) in the first lines, because the CLI does not load them; and runs `on-edit` only under `checks`.
- **For the rest of the talk:** only `ls`, `cat`, `grep`, `rg`, `head`, `tail`, `wc`, and `git` with `status`, `log`, `diff` or `show`, alone. Interpreters, scripts, package managers, what is joined or
  redirected and what is not recognised are asked each time.
- A question is marked as dangerous if it has `SMFF_ORDER`, `env -u`, `approve`, `workflow`, `127.0.0.1`, `push`, `rm`, `curl` or `sudo`. It is a help for the eye, not a wall.
- An unknown request of a CLI is refused.

**What is left.** The agent runs as the same user: a command that was allowed could read the secret of the panel or write its records. What makes it harder: the answer goes from the
panel to the follower by an inherited pipe, never by a file nor a socket with a name; `talk-answer` has no command in a terminal, as an exception to R2 of FEAT-014; the page takes the secret
out of its address once it was read, and keeps it for its tab. What a turn moved is said at its end (R6). The page says what is left, before a talk begins.

## Signatures and Structures

```
talks/<id>/  in the smff folder of Git, 0700:  talk.json { id, cli, session, folder, feature, step, may, state, begun, used }
                                              lines.jsonl  { n, at, kind: "person|agent|tool|result|question|answer|file|note", ... }   0600
GET /talks                       -> [{ id, project, title, state: "works|asks|rests|ended", since }]
GET /talk?id=<id>&after=<n>      -> { state, lines: [...], question: { digest, what, folder, options, danger } | null, used }     it waits up to 20 s for something new
actions: talk-begin, talk-say, talk-take-back, talk-answer, talk-stop, talk-delete
```

## Algorithm / Flow

1. The person begins a talk. The page shows its first lines, its folder and what the permission means; they confirm.
2. The panel starts the follower, in its own group, which takes the lock of the folder and starts the CLI.
3. Each line of the CLI is turned into one of ours and added to `lines.jsonl`. The page asks for those after the last one that it has.
4. The CLI asks the follower, in its channel, and waits; the page shows it; the answer goes back with its digest, which covers the tool, what it was given, the folder,
   the talk and a number of one use. A question that was answered or is over cannot be answered again.
5. The turn ends. The follower says which files and marks changed, and waits for a message for 30 minutes; then the CLI ends, and the talk rests until the next one.

## Error Handling

| Condition | Response |
|---|---|
| A line that is not understood | it is kept as a note and shown folded; if it is a request, it is refused |
| The CLI dies | the talk says how, keeps what there is and can be continued |
| The quota is over, or the CLI asks to log in | it says so with the words of the CLI, and what to do in a terminal |
| The hook fails or is late | the answer is no |
| The computer sleeps | what waits goes on waiting; the 30 minutes count only while it is awake |

## Alternatives discarded

- **A terminal in the page:** it is the CLI again, in a smaller window; it cannot join what is said to a feature, a piece or a change.
- **The Agent SDK:** it needs Node or Python in each project, and serves one CLI.
- **To talk to the interface of the model:** another account, another cost and another agent to maintain. SMFF uses the CLIs that each person has.
- **Rules that allow by likeness (`npm *`):** easy to grant and hard to see through. The exact command, or the project's own checks.

## Risks

- **The formats of the CLIs change:** the reading of each one is in one file, with its version; what is not known is shown and stops nothing.
- **More permission is more risk:** hence the gate, each question seen whole, and no way to allow everything. It is not a wall against what the person allows.
- **What the CLIs say of themselves was read, not seen:** phase 1 proves it, and without it nothing else is built (Q5).
- **It spends quota without being looked at:** a talk that nobody answers rests after 30 minutes.
