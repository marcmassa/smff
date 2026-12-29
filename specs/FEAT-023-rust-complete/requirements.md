# Requirements — All of SMFF in Rust: the frame and the first switch

> **Para quien aprueba, en cinco líneas:**
> - **Qué ganas:** el camino para que todo SMFF pase a Rust sin romper nada, y el primer paso real: el apunte de cuándo un agente empieza o acaba. Hoy tarda 81 milésimas; arrancar el programa, 13.
> - **Qué cambia para ti:** al actualizar un proyecto, SMFF te dice si falta el programa y cómo tenerlo. Un ordenador sin Rust podrá usarlo: le pasas un archivo y una orden que se pega entera.
> - **Qué cuesta:** esta parte, de 10 a 13 sesiones de un agente. **Todo el paso a Rust es grande: entre 93 y 148 sesiones, y entre 110 y 190 con las correcciones**, en cinco funciones. Con cuatro agentes a la vez, se tarda lo que 28 a 44 sesiones seguidas.
> - **Qué NO hace:** no toca nada de lo que protege tu código (comprobaciones, aprobaciones, `verify`, `integrate`), no añade funciones, no descarga nada, y casi no borra Python: el grueso se va al final.
> - **Qué decides:** las tres preguntas del final. Para trabajar en paralelo, también que haya cuatro funciones abiertas a la vez, y no tres.
>
> Feature FEAT-023 `rust-complete`, the first of five; `map.md` has the units, the order and the size of all. It begins when FEAT-021 has built its phase 6.

## Terms

- **Program, checkout, source digest, store, receipt, launcher:** as in FEAT-021.
- **Switch:** from one version of SMFF to the next, a command stops being served by Python and is served by the program.
- **Gate:** a command that can stop work, or that changes the state of a feature. **Hook:** a command that a CLI runs inside a session of the person. `on-agent` is a hook and no gate.
- **Ledger:** `rs/ported.txt`, a line for each file with Python that a project receives today, `python` or `ported`.

## Requirements

### R1 — Nothing is forgotten
- **Pattern:** Ubiquitous
- The ledger SHALL name every file with Python, also inside shell, that an export with any choice of modules has, and only those. The lines of Python of a whole export SHALL not pass a ceiling, and each switch SHALL lower it.

### R2 — What was ported is frozen
- **Pattern:** Unwanted
- IF a file in the state `ported` is not the one that was ported, by its digest, THEN the check of SMFF SHALL fail and name the crate where the same change is missing.

### R3 — The same, seen before the switch
- **Pattern:** Ubiquitous
- A command SHALL be switched only if Python and the program gave the same exit code, outputs, files and changes in Git over its list of cases. A list without a normal, a broken and a hostile case SHALL fail the check of SMFF, and so SHALL an accepted difference without its reason.

### R4 — A file for who has no Rust
- **Pattern:** Event
- WHEN the person runs `./rs/build.sh --pack` in their checkout, SMFF SHALL make one file for each target that they name, and print the whole order that takes it, with the source digest, the target and the digest of the program. It SHALL
  offer only targets where the program was run before, and SHALL send nothing.

### R5 — Taken only by that order
- **Pattern:** Event
- WHEN the person runs that order, SMFF SHALL put the program in the store only if the file, this computer and the answer of the program are those that the order says. Else it SHALL leave the store as it was, say why and exit 2. It SHALL
  need no Rust, Python nor network, and SHALL serve also before the project asks for that version.

### R6 — Known before anything is written
- **Pattern:** Event
- WHEN an update brings a switched command that the project can use and this computer lacks its program, the plan SHALL say it in its `notes`, with the two ways to have it.

### R7 — They change together
- **Pattern:** Unwanted
- WHERE an update takes a command from Python to Rust, or changes the launcher, its source digest or the catalogue: IF one of these, `bootstrap.sh` or a Python that the switch deletes was changed
  or kept by the person, THEN `update-apply` SHALL change no file, name it and say how it is solved. In any other update, a file that they kept SHALL stop nothing.

### R8 — A hook never bothers
- **Pattern:** Unwanted
- IF the program of a switched hook is missing, is not the right one, fails or gets input that is broken or has no end, or an update was cut, THEN the hook SHALL exit 0 without a word, write a whole line or none, and never run a program that
  is not the right one. Once it runs, the program SHALL end within 2 seconds.

### R9 — The way back
- **Pattern:** Event
- WHEN a project returns to the commit before this switch, by Git or by `update-restore`, its commands SHALL work as before in any clone, without the program and without Rust.

### R10 — The first switch
- **Pattern:** Event
- WHEN a CLI runs `on-agent`, the program SHALL write in the log the line that Python wrote, in half the time or less. The panel SHALL say that a project records only where the program can run. `agent_events.py` SHALL be gone.

### R11 — No gate is touched
- **Pattern:** Ubiquitous
- Every other command of a project SHALL be served as before this feature and SHALL give the same without the program.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| The migration is complete, and it can be counted | R1, R2 |
| Several agents at once | R1, R2, R3 |
| Whoever uses SMFF today is not broken, and can go back | R6, R7, R9, R11 |
| A gate is never served by a wrong or missing program | R11; then, the conditions in `design.md` |
| A computer without Rust can use it, with no company in the middle | R4, R5 |
| The first command works in Rust | R8, R10 |

## Open questions

| # | Question and options | Recommended, and what is lost |
|---|---|---|
| Q1 | At the end, the tests of SMFF: (a) those that call commands stay in Python, which never goes to a project; (b) all of them in Rust too | (a). They judge both languages with the same words. Lost: whoever changes SMFF still needs Python, and in its repository it is not gone. (b) can be done later; it may be as big as the migration (supposed) |
| Q2 | What is retired and not ported: (a) `spec-dirs`, `harness.sh` with its `context/`, and FEAT-009; (b) that, and the module `team`; (c) nothing | (a). It saves 2 or 3 sessions. Lost: a very old project passes first through the last version in Python; and installing from the market of Claude Code. (b) saves 8 to 13 more, but FEAT-010 has `team` approved and would have to be amended. `team` is ported unless you say otherwise |
| Q3 | (a) Five features, each with your yes; (b) one feature, one yes | (a). Lost: four more approvals. With (b) you would approve now what nobody has looked at yet |
