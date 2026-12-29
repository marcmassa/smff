# Requirements — The gates in Rust, built and not switched

> **Para quien aprueba, en cinco líneas:**
> - **Qué ganas:** lo que protege tu código (comprobaciones, pruebas de que algo está hecho, estados, `verify`, `integrate`) queda escrito en Rust y comparado con lo de hoy, caso a caso, antes de que nadie dependa de ello.
> - **Qué cambia para ti:** nada. Ningún proyecto usa esto, ni puede usarlo: el cambio es la función siguiente, FEAT-025, que se aprueba aparte. Si algo sale mal aquí, no se rompe nada.
> - **Qué cuesta:** de 24 a 33 fases. Calculo unas 3,4 sesiones de agente por fase (construir, revisar y corregir), por lo que pasó anoche: **de 80 a 110 sesiones**, y puede ser más. Con cuatro agentes a la vez, lo que duran de 11 a 15 fases seguidas.
> - **Qué NO hace:** no cambia ninguna orden, no toca el Python de los proyectos, no borra nada, y no trae las revisiones de equipo (`team`), que se pasan a Rust en FEAT-025.
> - **Qué decides:** si se construye así. Las dos preguntas del final ya están contestadas: se migra todo, `team` incluido, y antes de la 1.0.0. Donde Git no guarda SMFF, como en el primer proyecto, `verify` sigue como hoy: juzga la instalación de tu ordenador, y el resultado lo dice. Al aprobar aceptas también que la comprobación de Rust se parta en dos, con más tiempo para la que compila todo desde cero (R10).
>
> Feature FEAT-024 `rust-gates`, the second part of the migration; `map.md` here corrects that of FEAT-023. FEAT-023 is joined, so it can begin.

## Terms

- **Program, store, launcher, switch, gate, hook, ledger, twins:** as in FEAT-021 and FEAT-023.
- **Unit:** one of the crates `checks`, `pace`, `proofs`, `flow` and `factory`. With them the program serves `check.sh`'s project checks, `on-edit`, `phase-checks`, `suggest-checks`, `workflow-*`, `spec-digest`, `verify` and `integrate`.
- **To pass:** a gate ends in 0, or records or uses something as proof.
- **Candidate:** the tree that a gate judges: a commit in the verification tree, or the merge that `integrate` made.

## Requirements

### R1 — Nothing changes for a project
- **Pattern:** Ubiquitous
- Every command of a project SHALL be served as before this feature, with the program and without it, and no Python file that a project receives SHALL change. The program that a person builds or takes SHALL refuse every command of a unit, also when it is asked for by `program`; only a build for tests SHALL serve them.

### R2 — The same answer
- **Pattern:** Ubiquitous
- Each command of a unit SHALL give the exit code, the outputs, the files and the changes in Git of its Python in every case of its list. Each list SHALL have the projects and the protections that `design.md` names for it, and a difference SHALL be accepted only with its reason.

### R3 — A project is read with its own meaning
- **Pattern:** Ubiquitous
- What a unit asks of a project, and of its Git, SHALL be asked with the settings, the filters, the attributes and the hooks with which its Python asks it. A clean checkout with a filter SHALL never look changed.

### R4 — Not seen is not absent
- **Pattern:** Unwanted
- IF something that a gate needs may not be looked at, is cut, is too large, is no regular file, changes while it is read, or comes from a program that was killed, THEN the gate SHALL NOT pass, and SHALL say which one it was.

### R5 — The program that judges is that of the tree
- **Pattern:** Unwanted
- IF the program that runs is not the one that the project asks for, or an update of the project was cut and not finished, THEN a gate SHALL exit 2 before it uses a kept result, runs a check or changes a state. A hook SHALL do nothing, and answer as R9 says.

### R6 — The program of the candidate
- **Pattern:** Event
- WHEN `verify` or `integrate` judges a candidate, it SHALL ask for the exact program of that candidate before it looks at any proof. Which one it is, and what starts it, SHALL come only from the commit, and never from a file that was copied or was left by a run of before. WHERE Git ignores the whole of SMFF, the installation of the folder that asks SHALL judge, with the exact program that it names; the result SHALL say so, and SHALL never count as one judged by the commit, nor the other way. The same goes for the queue and for `--status`. IF nobody can know it, or it is missing, THEN it SHALL exit 2, print why, or the order that builds or takes it, compile nothing, and leave the main line where it was.

### R7 — Both languages take turns
- **Pattern:** State
- WHILE a check, a verification, a merge or a change of state runs in one language, the other SHALL wait or refuse as today, and SHALL read what the first one left.

### R8 — What a gate starts, ends with it
- **Pattern:** Unwanted
- IF a gate fails, passes its limits, is interrupted or is killed, THEN what it was judging SHALL NOT count as passed. However it ends, no check nor stack that it started SHALL stay where today none stays. The queue that `verify --start` leaves at work SHALL go on.

### R9 — The hook of each edit never bothers
- **Pattern:** Event
- WHEN `on-edit` runs, it SHALL keep its two forms: with `--reply-json`, only `{}` and exit 0, also after an error or when R5 refuses it, where today an error gives 1 and no answer; by hand, 0, 2 if something was found and 1 after an error, as today. It SHALL run the hooks of the project as today.

### R10 — The check of Rust stays short
- **Pattern:** Ubiquitous
- Alone, `test_rust` SHALL take at most 60 seconds, and so SHALL `test_rust_code` after a change in one unit. From nothing, `test_rust_code` SHALL take at most 180. Together they SHALL prove all that `test_rust` proves today, and run every test each time.

### R11 — Which command is a gate
- **Pattern:** Unwanted
- IF a command that the program serves is missing in the table of classes, is there twice, has another class than it should, or has only a part of its group, THEN the program SHALL refuse to run any command, and the check of SMFF SHALL fail.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| Nothing changes for who uses SMFF today | R1, R7 |
| What the gates decide in Rust is what they decide today | R2, R3, R8, R9 |
| A gate never passes because something could not be known | R4, R5, R6 |
| The conditions of the first gate (FEAT-023) that live in the program are met | R4, R5, R6, R9, R11 |
| The work can go on with several agents and a check that ends | R10 |

## Decided questions

| # | Question | Answer |
|---|---|---|
| Q1 | The module `team` (reviews and owners for several people): retired, ported, or left in Python | **It is ported,** with the gates, in FEAT-025. It follows from "migrate everything to Rust" (the owner, 2026-12-28), and FEAT-010 keeps what it has approved. It adds 9 to 13 phases there, some 30 to 45 sessions, and changes nothing here |
| Q2 | The migration costs some three times what the first map said: 350 to 500 sessions more, with `team`. Go on to the end, stop after the gates, or stop now | **Go on to the end, and before the stable version 1.0.0** (the owner, 2026-12-28). It is an estimate from one night: this feature is measured, and its true cost is told before FEAT-025 is approved |
