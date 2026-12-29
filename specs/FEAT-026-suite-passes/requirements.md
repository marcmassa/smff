# Requirements — A suite that passed is not run again for the same content

> Feature FEAT-026 from `feature_list.json`; this spec lives in `specs/FEAT-026-suite-passes/`. Before each merge SMFF runs all its own
> suites: 145, 37 minutes on the owner's computer (2026-12-29, awake, four lanes), also those that passed an hour before with
> the same files. This feature keeps the pass of each suite and does not repeat it while nothing that it depends on has changed.
> It is for the suites of SMFF in `tests/`. No project that uses SMFF sees a change.
>
> **Para quien aprueba (resumen):**
> - **Qué cambia:** antes de unir, en tu Mac solo se ejecutan las pruebas cuyo contenido no haya pasado ya, más un núcleo fijo.
> - **Qué se conserva:** GitHub las ejecuta todas en Linux y Mac con cada publicación, y antes de una versión estable se ejecutan todas aquí.
> - **Qué se arriesga:** si está mal declarado de qué depende una prueba, un fallo puede entrar en la rama principal y verse después en GitHub.
> - **Qué no arregla:** la primera vez que se cambia algo de `.agents/`, casi todo se ejecuta una vez.

## Requirements

### R1 — The same content is not run twice
- **Pattern:** Event
- WHEN the suites run and a suite already passed on this computer with the same inputs, the run SHALL count that pass and SHALL NOT run it.

### R2 — What the inputs are
- **Pattern:** Ubiquitous
- The inputs of a suite SHALL be the content and mode of every file of the tree that Git does not ignore, except those that its group declares it does not
  read, together with the system, the versions of Python, Git, Bash and Rust, and the variables that change what a suite does.

### R3 — In doubt, it runs
- **Pattern:** Unwanted
- IF a suite has no group, its group is not valid, a file or a version cannot be read, or the record of passes is missing, cut or of another format,
  THEN the suite SHALL run.

### R4 — A fixed core always runs
- **Pattern:** Ubiquitous
- The suites of the core SHALL run in every run, also with the same inputs.

### R5 — Only a true pass is kept
- **Pattern:** Event
- WHEN a suite ends well and its inputs are the same after it as before it, its pass SHALL be kept, whether it ran for a phase, for a whole
  verification or by itself, and also when another suite of that run failed. A suite that failed, was stopped or skipped a test SHALL leave no pass.

### R6 — The run says what it did not run
- **Pattern:** Ubiquitous
- Each suite that was not run SHALL be named with the time of its pass, and the end SHALL say how many ran and how many did not.

### R7 — All of them, when it is asked or needed
- **Pattern:** Event
- WHEN the suites run with `SMFF_SUITES=all`, on a computer without passes (as those of GitHub) or for a stable release, every suite SHALL run.
  `release-readiness` SHALL refuse a commit whose verification did not run them all.

### R8 — What a group declares is proved
- **Pattern:** Event
- WHEN a group is added or changed, a check SHALL run its suites in a copy of the tree without the files that it says it does not read, and each one SHALL
  run the same tests, pass and skip none.

### R9 — A project sees no change
- **Pattern:** Ubiquitous
- What `export` installs, `check.sh` and the checks of a project SHALL be as before this feature.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| What passed while it was built is not repeated at the merge | R1, R5 |
| A mistake runs more, never less | R2, R3, R8 |
| The protections are always tried | R4, R7 |
| It is known what was not run | R6 |
| No project changes | R9 |

## Decided by the owner (2026-12-29)

1. The passes of the phases count, and not only those of a whole verification. The risk is the one of today's records: an agent that can write in `.git`
   can write a pass by hand.
2. The core is the 12 suites of `design.md`, some 3 minutes.
3. The rule of FEAT-016 (R11, "the full verification SHALL use no earlier result") has an exception for the suites of SMFF. The checks of the projects keep it.
4. The tool is in Python: it serves only the tests and is not installed.
