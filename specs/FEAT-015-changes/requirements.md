# Requirements — Changes as a workspace, in the terminal

> **Para quien aprueba, en cinco líneas:**
> - **Qué ganas:** en la terminal ves todo lo que un agente terminó y aún no ha entrado en la línea principal, lees qué cambia, apuntas qué corregir, lo guardas y le das entrada.
> - **Qué NO tienes todavía:** ninguna pantalla. Pediste un espacio de trabajo y te gusta ver las cosas: la página del panel será otra función, cuando hayas usado esta con un cambio de verdad. Tampoco los títulos ni las conversaciones de GitHub.
> - **Cómo se usa:** `changes` dice qué espera; `changes <nombre>` lo explica y te escribe la orden siguiente, lista para copiar. Funciona igual con una rama de aquí o del servidor, y sin ningún servidor.
> - **Qué cuesta:** a tu cuenta, nada. A SMFF, un módulo opcional en Rust, de unos 135 KB de código, con límite de 150, que no van a tus proyectos. La primera vez en cada versión, preparas el programa con una orden que SMFF te escribe. La mayor parte es mirar sin ejecutar nada de otros y guardar sin perder nada tuyo.
> - **Qué decides:** las tres preguntas del final. La primera es si aceptas empezar solo por la terminal.
>
> Feature FEAT-015. Each requirement is written in strict EARS and is
> verifiable by at least one specific test.

## Where a person gets stuck today

| Step | Today |
|---|---|
| Know that something waits | `integrate --status` names branches; it does not see files without a commit, and an order never commits |
| See what it changes | `git diff`, in the right folder |
| Say what is wrong, and have it corrected | no place to write it |
| Keep the work of an order | `git add` and `git commit`, in the right folder |
| Know if it is good | in four places: `verify --status`, `workflow-validate`, the proofs, the log of the last check |
| Let it in | `integrate`, with the right name |

The first four rows are missing, and one place that says the next step.

## Terms

- **Change:** what a branch, or a folder of work, has and the main line lacks. **Main line, worktree, order:** as in FEAT-014.
- **Saved:** in a commit. **Remark:** what somebody says of a change, about all of it or about one line.
- **Let in:** the main line receives a change with `integrate`, which joins it in a copy apart and checks it whole first.
- **Server:** where `origin` is, such as GitHub. **Records:** the reviews and the remarks, in `progress/proofs/` and `progress/changes/`.
- **Closed list:** "What is looked at first", in `design.md`.

## Requirements

### R1 — All that waits, and nothing else
- **Pattern:** Event
- WHEN the person runs `changes`, SMFF SHALL list every branch and every worktree with a file, of any kind, that the main line lacks, not
  saved included, and none whose work is already in the main line of here or of the server, also when a server squashed it.

### R2 — From here or from the server, the same thing
- **Pattern:** Ubiquitous
- A branch of this computer, one that only the server has, as last fetched, and files that nobody saved SHALL be shown with the same facts.
  The main line of the server SHALL never be a change: when it is ahead, SMFF SHALL say so with the command that brings it.

### R3 — What it changes, whole
- **Pattern:** Event
- WHEN the person opens a change, SMFF SHALL show the difference of each file since the change left the main line, never cut, also when Git
  was told to hide the file. It SHALL name, with its size, each file that is not text, and name as "not looked at" each one with a filter that
  changed, or may have, and each repository inside.

### R4 — What to look at first
- **Pattern:** Optional
- WHERE a change touches a file of the closed list, SMFF SHALL put it before the others, with the reason.

### R5 — How it is, of that version
- **Pattern:** Ubiquitous
- Each change SHALL say, of exactly its last commit, whether a whole run of the checks passed, who reviewed it and whether that record came
  inside the change itself, and which files conflict with the main line; or that it is not known, and why.

### R6 — A remark keeps what it was about
- **Pattern:** Event
- WHEN somebody writes a remark, SMFF SHALL keep its author, date and commit, and for a line also its file, number and text, and SHALL
  show it with that old text and commit. A remark SHALL not change what is shown, compared or saved of the change.

### R7 — What is said travels
- **Pattern:** Ubiquitous
- The remarks SHALL be text files of the repository that two copies join without a conflict, and one command SHALL print the open ones as
  plain text, with the file, line, commit and old text of each.

### R8 — Save only what was read
- **Pattern:** Event
- WHEN the person saves a change, SMFF SHALL commit in its branch exactly the files that were shown. IF one is another now, THEN nothing
  SHALL change. IF a hook of the project changed what was saved, THEN SMFF SHALL say so and exit 3.

### R9 — Say what is not saved, and lose nothing
- **Pattern:** Unwanted
- IF a file has the name of a secret that the person did not name, or was not looked at (R3), THEN SMFF SHALL leave it out, name it and
  save the others. IF a merge is half done, there is no branch or an order works there, THEN it SHALL refuse with the way out. No file of
  the person SHALL be another afterwards. What was prepared SHALL stay as it was after a refusal or a failure, and after a save too for the
  files that were not in it; after a cut, SMFF SHALL say what to do.

### R10 — In the main line, only records
- **Pattern:** Optional
- WHERE the change is in the folder of the main line, SMFF SHALL save there only the records, and give the commands for the
  other files: a commit there for the list of features and the specs, a branch for the rest.

### R11 — The next step, with what was read
- **Pattern:** Event
- WHEN a change is shown, SMFF SHALL print whole the next commands, to review it and to let it in with the commit that was shown and in the
  folder where each one works, naming beside them the files that are not text. IF a file that is not saved in the folder of the main line is
  also in the change, THEN it SHALL name it before giving `integrate`. IF nobody reviewed a feature, THEN it SHALL say so, and let it in as today.

### R12 — What others wrote runs nothing
- **Pattern:** Unwanted
- IF a setting, an attribute or a hook of the repository, or of one inside it, names a program, THEN looking SHALL not run it. Names and
  texts of others SHALL be printed with what the eye does not see by its number, and quoted in each command.

### R13 — Nothing leaves, and nothing is deleted
- **Pattern:** Ubiquitous
- SMFF SHALL NOT contact a server, push, or delete a branch, a worktree or a file of the person: once a change is in, it SHALL give the
  command that removes its folder, with the ignored files that would go with it.

### R14 — Small and apart
- **Pattern:** Ubiquitous
- This SHALL be an optional module, `changes`, in Rust, of at most 200,000 bytes without its tests and a document of at most 8,000, that needs no other module but
  `program`. It SHALL have no implementation in Python, add no line of Python to the core and move no other limit.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| From "an agent finished" to "it is in the main line" without knowing Git | R1, R3, R5, R8, R11 |
| A workspace: look, say, ask again, decide | R3, R4, R6, R7, R11 |
| It is portable, and needs no server | R2, R7, R13, R14 |
| What an agent wrote cannot take over nor go in unseen | R3, R4, R8, R9, R10, R12 |

## Open questions

| # | Question and options | Recommended, and what is lost |
|---|---|---|
| Q1 | Do we begin with only the terminal? (a) yes, and the page is another feature, after you use this with a real change; (b) both now, some 110 KB | (a): the page stands on these same commands, and a real change will say what it must show. Lost for now: seeing it. You read in the terminal, write the number of the line and copy each command |
| Q2 | And the pull requests of GitHub? (a) later, if you miss them; (b) a small module right after this one | (a): SMFF's last merged pull request is of 8 December, and none of its 69 merges since was one. Their branches are seen already, after `git fetch`. (b) gives their titles, numbers and checks, those from a fork, and opening or merging one from the terminal. It costs about 15 KB (estimated), the program `gh` with your account, and a merge there skips the check of `integrate` |
| Q3 | Can SMFF make the commit of what an order left? (a) yes, when you ask, only of the files that you saw; (b) no, it gives the command | (a): without it, whoever does not program stops at the fourth row. Lost: SMFF stops being something that never commits your files. The commit has your name, and the hooks of the project run |
