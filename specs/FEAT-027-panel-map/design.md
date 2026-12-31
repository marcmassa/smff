# Design — The panel shows what a project is, who does what, and moves

> Technical decisions of FEAT-027. The prototype of 2026-12-30 is the reference of how it looks and moves; its code is not used.

## Summary

A new crate reads what each project declares and gives a small graph. The page draws it, shows the task of each agent from what is
already recorded plus one short title, and moves between views with what the browser has, without a library.

## Affected Files

| File | Action | Reason |
|---|---|---|
| `rs/map/` | create | reads the pieces and connections of a project (R1, R2, R4) |
| `rs/panel/src/answers.rs`, a new `project_map.rs` | modify, create | the route `/map` and its cache; it asks Git and gives the crate what it needs (R1, R9) |
| `rs/log/src/agent_events.rs`, a new `titles.rs` | modify, create | the title of a sub-agent (R7) |
| `rs/panel/src/{swarm,agents,tasks}.rs` | modify | each task of a phase, its files and the title (R6, R7) |
| `.agents/panel/map.js`, `map.css`, `task.js`, `move.js` | create | the map, the card of an agent, the movement |
| `.agents/panel/{app,agents,modules,projects}.js` and their styles | modify | use them; the areas by size leave (R5) |
| `.agents/adapters/claude-code/agent-hooks.json.tmpl` and its `README.md` | modify | one more event, for the tool `Agent` (R7) |
| `docs/panel.md`, `docs/telemetry.md`, `docs/compatibility.md` | modify | what is new, `map` and `titles`, and which CLIs tell a title |

## What is a piece

`map` starts no process and opens no file by itself: `panel`, with the Git that it already protects, gives it the tracked files, the
commits and a reader with a limit that follows no link. Of a file above 1 MB, it says that it was not read.

| It is read from | Piece | Connection that is declared |
|---|---|---|
| `Cargo.toml` | each package; an application if it has a binary | dependencies by `path`, its own or of the workspace |
| `package.json` | each package; an interface if it uses React, Vue, Svelte, Angular or Next | dependencies on another package of the repository |
| `pyproject.toml`, `requirements.txt` | each one; an application | local dependencies |
| `go.mod`, `go.work` | each module; an application if it has `package main` | `replace` to a folder, and imports of another module |
| compose files outside tests | a service with `build` is an application; a known image of data is a store | `depends_on` |

- **Deduced:** a piece that uses the client library of a store that the compose declares; an interface and the application that
  serves HTTP; both only if the two ends exist.
- **Shared:** a library that three or more pieces of different groups use, and that uses none of them.
- **Too many:** above 24 pieces, those with the same two first folders become one, then those with the same first folder.
  A connection that another path already explains is not drawn; it is in the list of the piece.
- **Columns:** the longest path from who is used by nobody; at most six; the stores last. The order in each column is the one
  with fewest crossings after eight passes.
- Test data, examples and vendored folders do not count. JSON is read with `base::json`; of TOML, a small
  reader of its own takes tables, texts, lists and inline tables; of YAML, only `services`, `image`, `build` and `depends_on`: a file that uses more than it understands is named (R2).

## Signatures and Structures

```
GET /map?project=<root>
{ "pieces": [{ "id", "name", "kind": "ui|app|module|shared|store", "tech", "path", "files",
               "inside": [[name, files]], "days": [21 numbers], "last": {"at", "text"} }],
  "uses": [[from, to, "declared|deduced"]], "hidden_uses": [...], "problems": [{"file", "why"}], "digest" }

agentic.json: "map": { "names": {path: name}, "kinds": {path: kind}, "groups": {name: [path]}, "uses": [[path, path]], "hide": [path] }

titles.jsonl, beside the activity log, 0600: {"at", "session", "id", "title"}
```

The identifiers of `titles.jsonl` are those of the log. Each write drops the lines above 14 days or 2 MB, and the panel ignores older
ones. It does not pass by `emit`: so neither the log nor telemetry can receive it. A write that fails says nothing and stops nothing, as with the log.

## Algorithm / Flow

1. The page asks for the map of the project that it shows. The server keeps it by `HEAD`, the index, the files that declare
   pieces, `agentic.json` and the day; only when one changes it is read again. The small maps of Projects come from the same place.
2. A sub-agent starts: `agent started` is written as today. After the tool `Agent` (`PostToolUse`), the hook gives `agentId` in
   `tool_response` and `description` in `tool_input` (documentation of the CLI, read on 2026-12-30; T4 proves it with one
   recorded by a real session), and only those two are kept. In the background that is at once; in the foreground, when it ends, and until then its
   task is said not to be recorded.
3. The view Agents joins session → sub-agent → feature and phase → tasks of `tasks.md`, and → pieces by the
   line *Owns* of the phase when it has one or, without it, by the files that the branch of the feature changed. Of *Owns*, each path
   between quotes counts, with `{a,b}` and `*`; words such as "the rest of" do not.
4. Changing view: `document.startViewTransition`, with the side as a variable; the map has the same name in both views. The data that
   comes in the middle waits for the end of the movement; a click ends it.

## Error Handling

| Condition | Response |
|---|---|
| A file that declares pieces is broken | it is named, the rest is drawn |
| The project does not answer in time | what the panel does today with a slow project |
| Nothing declares a piece | the view says it and offers `map`, with its first lines ready to copy |
| A title with an escape or a line break | one line, cut at 120 characters; it reaches the page as text |

## Alternatives discarded

- **A library of graphs (D3, ELK):** the panel would no longer be small nor without a build; 24 pieces do not need it.
- **An agent that draws the map:** it costs tokens, it ages, and it can invent; what the project declares does not.
- **The title in the activity log:** its contract says that it has no titles, and other programs read it.
- **To keep the areas by size:** they answer how much it takes, which nobody asks. The size stays in the list of modules.

## Risks

- A project with an unusual layout gives a poor map: hence `map` in `agentic.json` (R4), and the view says what it did not understand.
- A title can hold something private: it stays in the machine, only for the owner of the account, 14 days, and it can be turned off.
- A project needs its adapters rendered again to keep titles; until then, its agents are shown as today.
