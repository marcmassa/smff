# Design — The chain of each feature

> Technical decisions of FEAT-028.

## Summary

The panel already reads what is recorded of a feature, but only shows its present stage. A new crate puts those records in order, with
the time of each step and of each wait; the view Line draws it when a feature is opened.

## Affected Files

| File | Action | Reason |
|---|---|---|
| `rs/chain/` | create | steps, columns, waits, branches of a feature, next step (R1 to R4, R6) |
| `rs/panel/src/`: a new file and its route | create, modify | gathers what `chain` needs, and `/chain`; at most 3,500 bytes (R7, R8) |
| `rs/panel/src/given.rs` | modify | the pieces of a phase, as they are worked out for an agent (R2, R5) |
| `rs/kernel/src/events.rs`, `rs/briefs/src/next.rs` | modify | `phase checked` also with `pass`, once, when the checks of a phase passed (R2) |
| `rs/factory/src/integrate.rs` | modify | `merge finished` with its feature (R1) |
| `.agents/panel/chain.js`, `chain.css`, `text-chain.js` | create | the chain |
| `.agents/panel/{line,piece,place}.js` | modify | open it; a piece names its features; the branches of a feature are with it (R4, R5) |
| `.agents/schemas/activity.json`, `docs/telemetry.md`, `docs/panel.md` | modify | what is new |

## The steps

| Step | Begins | Ends | From |
|---|---|---|---|
| Spec | `spec started` | to `spec_ready` | the log; else the first commit of its folder, deduced |
| Approval | to `spec_ready` | `approval recorded` | the log and the record of the spec |
| Phase n | `phase checked` with `build` for n | the same with `pass`; else the commit of its last mark, deduced | the log, `tasks.md`, Git |
| Review, round n | `review started` | `review recorded` | the log |
| Corrections n | `review recorded` with `changes` | the next `review started` | the log |
| Verification | `verification started` | `verification finished` | the log, by the commit |
| Main line | the merge | the same | Git |

- **A phase that was handed out by hand** has no `build`: it begins with the first agent whose title says its number, deduced; else its beginning is not recorded.
- **At the same time:** two phases whose times overlap by more than a minute share a column.
- **Its checks:** `checks_failed` and `pass` of the log. If no check of the project has the stage `phase`, it says "no checks declared".
- **Wait:** a hole above one minute between the end of a step and the beginning of the next. It waits for a person before an approval; for a
  turn, when the queue of verifications says so; for nobody, if no session worked in it; else, what it waits for is not said.
- **Branches of a feature:** its own (`feat/<name>`), those whose merge into it is in its history, and those not joined that begin at a commit that only it has, unless
  their name has another feature or begins with `fix/`.
- **Next:** the first step without an end, by the state of the feature. It is a word that the page translates, and the command, which is that of
  `.agents/commands/`.

## Signatures and Structures

```
GET /chain?project=<root>&feature=<key>
{ "steps": [{ "id", "kind": "spec|approval|phase|review|fix|verify|main", "n", "title", "state": "done|now|todo|failed|unknown",
              "from", "to", "source": "log|git|deduced|null", "column", "tasks": [done, all] | null, "pieces": [{id, name}],
              "agents": count | null, "checks": "pass|failed|none|null", "failed": [names] }],
  "waits": [{ "after": id, "seconds", "for": "person|turn|nobody|null" }],
  "work": seconds, "waited": seconds, "branches": [names], "next": { "do": word, "who": "person|agent", "command": text } | null, "digest" }
```

`chain` starts no process and opens no file: `panel` gives it the events, the tasks, the commits and the merges, as with `map`. A past moment is worked
out by the page with `from` and `to`; `next` is only of now.

## Algorithm / Flow

1. The person opens a feature. The page asks for its chain; the server keeps it by the log, `tasks.md`, the branches and `HEAD`.
2. The chain is drawn from left to right; at 360 px, from top to bottom. A step opens beside it with what it has inside.
3. While it is open, it is asked for again only when `/data` says that the feature changed.

## Error Handling

| Condition | Response |
|---|---|
| Two sources give another time to a step | that of the log |
| A step ends before it begins | its time is not recorded |
| A project without a log | the chain has what Git and `tasks.md` say, all deduced |
| More than 60 steps | the rounds and phases that ended become one step that opens |

## Alternatives discarded

- **A diagram of Gantt with a scale of time:** a night without work would take almost all of it. The waits are in proportion among them, with a longest one.
- **To do each step from here with an order:** an order runs no command: it could neither try what it builds, nor mark its tasks, nor save (Q2).

## Risks

- Old features have few records: their chains will say "not recorded" in many steps. It is true, and those from now on will have them.
