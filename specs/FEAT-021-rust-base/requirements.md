# Requirements — The base for Rust

> **Para quien aprueba, en cinco líneas:**
> - **Qué ganas:** SMFF podrá tener comandos nuevos en Rust. El primero será `changes`, el que te enseña lo que un agente terminó. Esta función solo pone el camino: por sí sola no te enseña nada nuevo.
> - **Qué cambia para ti:** nada en lo que ya usas. Un proyecto sin lista de módulos recibe dos archivos pequeños, de menos de 4 KB. Si usas un comando en Rust, preparas el programa una vez por versión, con una orden que SMFF te escribe entera. Se guarda en tu ordenador, fuera de tus proyectos.
> - **Qué cuesta:** a tu cuenta, nada. Prepararlo tardó tres segundos en la prueba, y tardará más cuando crezca. En tu Mac ya tienes lo necesario.
> - **Qué NO hace:** no pasa a Rust nada de lo que hoy funciona, ni borra nada. Eso irá después, comando a comando, y cada uno con tu aprobación.
> - **Qué decides:** las dos preguntas del final. La primera es si dejamos para después los ordenadores que no tienen Rust.
>
> Feature FEAT-021 `rust-base`. That new code is in Rust was decided by the owner on 2026-12-27. Each requirement is written in
> strict EARS and is verifiable by at least one specific test.

## Terms

- **Program:** `smff`, one executable with a subcommand for each command that is in Rust.
- **Checkout:** a copy of the repository of SMFF, with the source of the program. A project has none.
- **Source digest:** a SHA-256 of all that is compiled. It names a version of the program.
- **Store:** a private folder of the person, outside every project, with the programs that they built.

## Requirements

### R1 — Built when the person asks
- **Pattern:** Event
- WHEN the person runs `./rs/build.sh` in their checkout, SMFF SHALL build the program from a copy of its source and put it in the store, without the network and
  without a setting or a variable of the person or of a folder above. With a source digest, it SHALL build that version from the history of the checkout, and compile nothing if none is it.

### R2 — Only the store decides
- **Pattern:** Ubiquitous
- A project SHALL only name a source digest. A command that runs in a project SHALL run only a program that is in the store because of `build.sh`, or because the person took it
  by an order that they were given, with its digest (FEAT-023), and SHALL NOT run, build nor load anything of the `rs/` that the project may have.

### R3 — The right one, whole
- **Pattern:** Unwanted
- IF the program is not the one that the receipt of the store gives for that source and this target, or its digest, worked out before each run, is another, or the store is not
  private to the person, or the launcher is not the one that was installed, THEN SMFF SHALL not run it, SHALL say why and SHALL exit 2.

### R4 — When it is not there
- **Pattern:** Unwanted
- IF a command needs a program that the store does not have, THEN SMFF SHALL exit 2 and print the whole command that builds it, and SHALL say if its source had no commit when it
  was installed, for then only that checkout can build it. It SHALL NOT build or download anything by itself.

### R5 — Versions side by side
- **Pattern:** Ubiquitous
- The store SHALL keep each program once, under its digest, for all the projects that name it. A build that is cut, or two at once, SHALL
  leave no program that can run and is not whole, and SHALL never write over one that is there.

### R6 — Two small files, or none
- **Pattern:** Optional
- WHERE the list of modules of a project has `program`, or there is no list, which means all of them, it SHALL receive the launcher and the source digest, in its inventory, and no source of Rust
  nor executable. WHERE the list does not have it, it SHALL receive neither, and nothing of it SHALL be worked out nor said.
- From the first command of the core that is served by the program (FEAT-023) the launcher and the source digest are of the core: every project SHALL receive them.

### R7 — The whole way, seen
- **Pattern:** Event
- WHEN `program --version` runs in a project, the program SHALL answer from Rust with the source digest that the program was built from.

### R8 — Rust is checked as the rest
- **Pattern:** Event
- WHEN the whole check of SMFF runs, it SHALL check format, `clippy`, tests, the closed list of crates, the limits of size and that no code of SMFF is
  `unsafe`, without the network, in at most 60 seconds when run alone. IF Rust is missing there, THEN it SHALL fail. The check of a project SHALL NOT need Rust.

### R9 — One command, one language
- **Pattern:** Ubiquitous
- A command SHALL be served by one language in each version, and a module that is new and needs `program` SHALL have no file of Python. This feature SHALL delete no Python, SHALL switch no command and SHALL add no line of
  Python to the core.

### R10 — What is common, once
- **Pattern:** Ubiquitous
- The crate `base` SHALL give JSON, visible names, digests, safe paths, and a Git that reads without running anything of others, and that refuses when it cannot
  read the settings of a repository. It SHALL have the tests of the panel and depend on nothing of it. A commit that the person asks for is not a reading.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A new command in Rust can be written, installed and run | R1, R7, R8, R10 |
| A project cannot make this computer run what the person did not build | R2, R3, R4 |
| Whoever does not want it does not notice it | R6, R9 |
| Several projects and versions, no company in the middle | R1, R4, R5 |

## Open questions

| # | Question and options | Recommended, and what is lost |
|---|---|---|
| Q1 | A computer without Rust: (a) later, in a feature of its own; (b) now, with a file that you make and they take | (a): only optional commands will need it. Lost: until then, a colleague without Rust cannot use `changes`; all the rest works. It has to exist before anything of today passes to Rust. (b) is one or two more sessions |
| Q2 | `base` takes five parts of the panel in Rust, which another agent is correcting: (a) wait for its gaps 04 and 07; (b) copy them now | (a). Lost: `changes` waits for that work; the first four phases do not. (b) leaves two copies, one with known faults |
