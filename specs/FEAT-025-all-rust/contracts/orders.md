# Contract: orders

## 1. Command: `order`

| Form | Options |
|---|---|
| Begin | `--cli=claude\|codex --may=read\|write`, `--folder --minutes --feature`, `--new-feature` (needs `write`, no `--feature`), `--until-closed=<fd> --json` |
| Continue | `--resume=<id>`, `--may` (rule 1), `--minutes` (stays if not given); no `--cli`, `--new-feature` |
| Stop | `--stop=<id>` |

No short forms of options. Text by standard input. Exit: 0 ended well (stop: it has ended); 1 not (stop: something may run); 2 nothing began, or a bad option. `--json`: the record in one line once the CLI runs, and again at the end. Callers: panel (`order_follow.py`: first line, last line, code), `create`, `docs/orders.md`.

## 2. Files

`<common git folder>/smff/orders/`, 0700; files 0600. **`o-<13 digits of ms>-<6 hex>/`** has:

- `order.json`: `{id, cli, folder ("." is the main copy), feature, may, new, session, commit, pid, since, child: {pid, since}, from, to, result, why, code, files, more, answer, report, continues, minutes, added, moved: [{id, status, approval, folder}], spec: {ready, why, said}}`. Times `YYYY-MM-DDTHH:MM:SSZ`. `result`: running, pass, fail, stopped, limit, cut. `why`: left, panel, signal. Unknown fields stay.
- `text`, `start` (`{base, files: {path: mark}}`), `tools` (`{path: mark}`), `last`, `answer.md`, `output`.
- Mark of a file: `<digest> <mode & 0o100>`, `link <to>`, `folder <digest>`, `size …`, `other …`, `unread …`, or null.

**`.turn-<dev>-<ino>`** of a folder: `<id> <may>` (or `create write`), under `flock`, never deleted; `changes` reads it. **`.approvals`** (lock: `.approvals.lock`): `{open: {id: {new, folders: {path: {feature: [status, mark, mark of the work record, needs one]} or null}}}, left: {feature: [mark or null]}, person: {feature: [mark]}, lost?: bool}`. `lost`: one of before could not be read; only `person` counts. This mark: 24 hex of the digest of the approval in JSON as Python writes it (sorted keys, `, ` and `: `, ASCII): **the same bytes, or old approvals are asked again**.

`<cache>/harness-verify/runs/<id>`: `{folders, runs}`, the programs that Git would run before the order.

## 3. Rules

1. **Permission** is always said. `write` is never taken from a record: if it says `write`, `--resume` without `--may` refuses and says to add `--may=write`. The exact words:
   - Claude: `-p --session-id|--resume <s> --output-format json`, then read: `--permission-mode plan --tools Read,Grep,Glob --strict-mcp-config --setting-sources user --disallowedTools mcp__*`; write: `--permission-mode acceptEdits --strict-mcp-config --disallowedTools mcp__*`; write of a new feature: that and `--setting-sources user`.
   - Codex: `exec --json -o <last> --sandbox read-only|workspace-write --ignore-rules -c approval_policy="never" [resume <s>] -`.
   - A CLI whose help lacks one of them, or its value, is refused. None that skips permissions, sandbox or trust is used.
2. **Programs.** The CLI, `git` and `ps` never come from the project or its worktrees, also by a link. File, size and times of the CLI are looked at again before it starts.
3. **An order begins no order** (`SMFF_ORDER` in the environment), approves no spec, waives no review.
4. **One in each folder.** One that writes is alone in the worktrees inside too. All that it started holds the turn. A record's folder counts only if it is of this repository, **also for `--stop`**.
5. **Time:** 60 minutes, at most 1,440, a record's too, on a clock that counts sleep.
6. **It ends** by its time, `--stop`, TERM, INT, HUP or the closed pipe; if who follows it is killed or suspended, a second process does it: the guard. TERM 10 s, KILL 4 s, to all that it started: group, descendants, and those with its mark. Only one of the two writes the end.
7. **Nobody else's process is ended:** a number counts only with its start (2 s of play); what is not shown to be of the order is named and left. A verification that a Git hook queued goes on, also of the order's own commit; its entry is never lost.
8. **Before the CLI is there**, guard and record know its number.
9. **Whose an approval is.** What a writing order may have approved or begun, in its folder and copies inside, waits for the person. If a list or ledger cannot be read, nothing of before counts. One given in a terminal counts only out of an order and while none writes.
10. **After it, SMFF runs nothing that it changed:** no Git with a new filter or hook, no hook of the project, no changed command. One that continues is compared with the `tools` of the first. If `.agents`, `hooks` or `check.sh` changed, the feature stays `pending`.
11. **New feature:** the fixed text may be reworded, not its limits (table). The person's text is data, between marks with its digest. Only a spec that passes goes to `spec_ready`, never further.
12. **Private.** The text is in no argument nor log. No link is followed, no pipe waited for, no control shown.
13. **The record** is whole in each moment, and never says `running` for what ended, also with a full disk.
14. **What starts is what was shown:** orders compares it for the panel (table); if not, exit 2.

What the CLI says is read in one place, line by line (`Heard`), and a fault there changes no end.

## 4. A person can

Ask, also for changes or a feature with its spec; answer; stop any; see text, answer, files, what it approved; use the answer as a report.

## 5. Changes

1. **Two languages.** `--stop` and `follows` know by its words an order that the Python follows (`…/orders.py --`, also after `python -IBS -c """Private entry …`, from the panel) and one of the program (`<store>/<digest> order`). So the verification: `…/verify.py --root <r> --drain` and `<store>/<digest> verify --root <r> --drain`, and just before it `/bin/bash -pc … verify`, which starts the second: without this one a stop can lose the queue.
2. Nothing is loaded late.
3. `team_policy` active: a new feature stays `pending`, why `team`, with the new text; the work record's approval is still read.
4. The guard and the start of the CLI are private steps: a step notes its number and becomes the CLI.
5. New refusals, exit 2: `--resume` of one that wrote, without `--may` (today it writes); a record's minutes out of the limits. The page sends the permission shown. No field changes.
6. **The record of a creation** (`create.json`) is kept out of the repository before an order that writes, with its digest in `creation` of `order.json`, and put back at its end: *create*, 5 (review, 2026-12-30).
7. **Who follows an order** is known by its guard, `<store>/<digest> order --step=guard <id>`, and not by the record; that of the record counts only without a guard. It writes the record again if it is another; while an order is followed or has the turn, it has not ended (review, 2026-12-30).

**Sizes.** Text and answer 512 KB; output 200 KB; JSON answer 4 MB, line 64 KB; 1,000 files named; 500 MB read in a look; 50 orders kept. Slow: `ps` each second, hashing, the CLI's help (20 s at most).
