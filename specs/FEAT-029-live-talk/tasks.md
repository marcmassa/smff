# Tasks — To work with an agent from the panel, live

> Each `##` heading is a phase, for one fresh sub-agent. *Owns* says the only files that it may change; each one owns the `tests/test_rs_*.sh` of
> its new tests. Phase 1 goes alone and may end the feature. No test starts an agent CLI: they use an invented one, that says what was recorded in phase 1.

## Phase 1 — The proof

*Owns:* `progress/`, `tests/fixtures/talk/`

- [x] **T1** — With the owner's approval of each one, short real talks with Claude Code, in an empty project: the gate with a rule that allows in the person's settings and with the hooks turned off; a refusal with its reason, a question with options, a hook that ends late, a sub-agent that runs a command, a stop and a resume. What was seen, without private text, is what the invented CLI will say _(R2, R3, R4)_
- [x] **T2** — The same with Codex, with what `untrusted` lets through, and whether it goes in _(R4, R13)_

## Phase 2 — What is shared with the orders

*Owns:* `rs/held/`, `rs/orders/`, `rs/desk/`, `rs/flow/`, `rs/Cargo.*`, `tests/bun/rust-check.js`. Needs 1

- [x] **T3** — The guard, the lock and the end of a group go to a crate of their own, with the limit of what leaves `orders`, and the tests of the orders unchanged _(R12, R13)_
- [x] **T4** — A review with the name of a person is refused inside; what moved is said _(R6)_

## Phase 3 — The follower

*Owns:* `rs/talk/` but for the files of phases 4 and 7. Needs 2

- [x] **T5** — Begin, say, stop, rest and resume; the lines of Claude Code; what is kept _(R2, R3, R8, R9, R10, R12)_
- [x] **T6** — Tests: a CLI that dies, one that says what nobody knows, two in one folder, the panel that ends, what is kept and its permissions _(R2, R3, R8, R9, R12)_

## Phase 4 — The gate

*Owns:* `rs/talk/src/{ask,may}*`, `tests/bun/rs-talk-ask*`. Needs 3

- [x] **T7** — The hooks and rules, the three permissions, the pipe, what can be allowed for the rest of the talk _(R4, R5, R6)_
- [x] **T8** — Tests: a rule of the person that allows, `disableAllHooks`, a declaration of checks that changed, `env -u SMFF_ORDER`, a file of `progress/proofs/`, each way of joining commands, text that cannot be seen, an answer of another question or used twice, a hook without its follower _(R4, R5, R6)_

## Phase 5 — The server

*Owns:* `rs/panel/`, `rs/update/src/build.rs`, `rs/inputs`, `.agents/schemas/modules.json`, `tests/zones.txt`, `tests/bun/rs-panel*`. Needs 4

- [x] **T9** — `/talks`, `/talk`, the actions, what waits for a person, and the module with its page still empty _(R1, R7, R11, R13)_
- [x] **T10** — Tests: without the secret, a wait that is cut, two pages at once _(R2, R7)_

## Phase 6 — The page

*Owns:* `.agents/talk/`, `.agents/panel/`. Needs 5

- [x] **T11** — The talk, its questions, writing and stopping _(R2, R3, R4, R10)_
- [x] **T12** — Where one begins and what it says before, what waits, the notice, what comes next; the secret out of the address; the talks that wait, in Agents _(R1, R5, R6, R7, R11, R14)_

## Phase 7 — Codex

*Owns:* `rs/talk/src/{codex,ask,may}*`, `tests/bun/rs-talk-codex*`. Needs 5

- [x] **T13** — Its channel, its questions and its end, with their tests _(R2, R3, R4, R13)_

## Phase 8 — In the browser, and documents

*Owns:* `tests/bun/rs-page*`, `docs/`. Needs 6 and 7

- [x] **T14** — Tests: a talk that changes a file, asks for a command, is refused, corrected, stopped and continued; by keyboard, at 360 px, in both themes; one that waits is answered and closed from Agents _(R2, R3, R4, R7, R11, R14)_
- [x] **T15** — `docs/talk.md`, `docs/panel.md`, `docs/orders.md` _(R5, R6, R9)_

## Closure

- [x] **T16** — Document traceability `R<n> ↔ test` in `progress/impl_live-talk.md`
- [x] **T17** — Hand over to the independent review, with one of security, and resolve its findings
