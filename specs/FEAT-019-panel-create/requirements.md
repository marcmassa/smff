# Requirements — Create a project from the panel

> **Para quien aprueba, en cinco líneas:**
> - **Qué ganas:** creas un proyecto desde la página, con un nombre y unas frases, sin saber nada de SMFF.
> - **Cómo se ve:** en Proyectos, «Crear un proyecto». El panel hace la carpeta, un agente escribe una página, tú la aceptas o pides cambios, el agente escribe el resto y el panel lo prepara y lo comprueba.
> - **Qué cuesta a tu cuenta:** dos órdenes a Claude Code o a Codex, más una por cada cambio que pidas. Cada una se confirma antes. Sin ninguno de los dos, el panel te da el texto para el agente que uses.
> - **Qué cuesta a SMFF:** un módulo nuevo, `create`, de menos de 75 KB, medido con las fases 1 a 4 hechas. Ningún límite de hoy se mueve.
> - **Qué decides:** las cuatro preguntas del final. Cada una trae su respuesta propuesta.
>
> Feature FEAT-019. Today a new project begins in a terminal: the person asks an agent to follow `.agents/INSTALL.md`. With this
> feature they begin it on the page of the panel. It uses what exists: the installation of `INSTALL.md`, the orders of FEAT-014
> and the list of FEAT-018. Each requirement is written in strict EARS and is verifiable by at least one specific test.

## Terms

- **SMFF:** the framework that a project has in its folder `.agents/`. **Copy of SMFF:** the folder with the repository of SMFF
  itself, from which the panel is opened. **Panel:** the page on this computer that shows every project with SMFF.
- **Agent program:** Claude Code or Codex, installed on this computer. **Order:** a text that the panel sends to one, which works
  without a window and spends the quota of the person's account.
- **Page of the project:** the file `PROJECT.md`: what the project is, its limits, its parts, its technologies and its first
  features. The person agrees to it before anything else is written.
- **Creation:** all the steps, from the form to a project that is ready: folder, page, agreement, other documents, setting up.
- **Setting up:** the last step. SMFF writes the roles of the agents and the files that each agent program reads, and checks
  the project.
- **Own agent:** any agent that the person opens by themselves, outside of the panel.

## Requirements

### R1 — A name and a few words are enough
- **Pattern:** Event
- WHEN the person confirms a name, a place and what they want to build, the panel SHALL create the folder with a git repository
  and the files of SMFF, and add it to the list of projects.

### R2 — A place that does not serve is refused before anything is written
- **Pattern:** Unwanted
- IF the place or the name is one of the table "Places that are refused" of `design.md`, THEN nothing SHALL be written, and
  the page SHALL say which case it is and what to do.

### R3 — The folder is there whole, or is not there
- **Pattern:** Unwanted
- IF making the folder fails, is cut, or two are made at once in one place, THEN that place SHALL hold one whole project or
  what it held before.

### R4 — A disk that moves files is said
- **Pattern:** Optional
- WHERE iCloud copies the place, or it is on a network disk, the page SHALL say what can go wrong before the person confirms.

### R5 — Nothing is spent without a yes
- **Pattern:** Unwanted
- IF the person has not confirmed that order, with its agent program, its whole text, its limit of time and the notice that it
  spends their account, THEN it SHALL NOT start. The form SHALL say, before the folder is made, how many orders there will be.

### R6 — The person agrees to the page
- **Pattern:** Event
- WHEN the page of the project is written, the panel SHALL show all of it, also what a drawn page hides, and wait. The person SHALL be able to ask for a
  change, which is one more order, or to agree, which writes their name and the date in it.

### R7 — Only what the person read counts as agreed
- **Pattern:** Unwanted
- IF the page is not the text that the person agreed to on the panel, THEN neither the second order nor the setting up SHALL
  be offered, and the panel SHALL say why.

### R8 — Nothing planted is run
- **Pattern:** Unwanted
- IF the project has anything besides the files of SMFF as they were, the documents that the orders had to write and plain documents, by
  the rule "What can be there" of `design.md`, THEN the panel SHALL run nothing of it nor allow another order, and SHALL name each file
  with what to do about it.

### R9 — The panel sets up and checks
- **Pattern:** Event
- WHEN the documents are written and the person confirms, with the agent programs that they will use, the panel SHALL set up the project
  and check it. Only if nothing of the template is left and `./check.sh` passes SHALL it be shown as ready, whatever an agent
  said. One that was handed over (R11) SHALL never be shown as ready, but as finished and not checked by the panel.

### R10 — What stopped can go on
- **Pattern:** State
- WHILE a creation is not over, also after the panel or the computer stopped, the page SHALL show what is done and what is
  next. Going on SHALL NOT repeat a step that was finished, and SHALL give the same files as one that was not cut.

### R11 — There is always a way without orders
- **Pattern:** Event
- WHEN the person hands the creation to their own agent, which no order can do for them, the page SHALL give one text with which that agent
  goes on to the end by `INSTALL.md`, and SHALL show what is left until nothing is. WHERE no agent program can take an
  order, the form SHALL say it before the folder is made.

### R12 — Nothing else runs in the project meanwhile
- **Pattern:** State
- WHILE a creation is not over, the panel SHALL refuse in that project every action but those that the step asks for, stopping an order,
  answering a report and taking it off the list. This SHALL hold when each one begins, and not only when it is confirmed.

### R13 — Nothing leaves the computer, and nothing of the person is deleted
- **Pattern:** Ubiquitous
- No step SHALL commit, push, make a remote repository, or delete or write over a file that SMFF did not write. The
  page SHALL say, before the folder is made, how to undo it, and at the end SHALL give the command of the first commit.

### R14 — Small, apart, and a page like the others
- **Pattern:** Ubiquitous
- This SHALL be an optional module, `create`, under the size of Q1. It SHALL add no line of Python to the core and move no limit that
  exists. Without it the panel SHALL work and not offer it. The page SHALL keep the rules of FEAT-013 R20.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A project is created from the panel by someone who does not know SMFF | R1, R2, R4, R9 |
| The account is spent only when they say so | R5, R10 |
| They agree to what will be built before the rest is paid | R6, R7 |
| It ends also without an agent program | R11 |
| What an agent writes cannot take over the computer through the panel | R8 |
| Whatever stops, nobody loses anything | R3, R10, R12, R13 |
| SMFF stays small | R14 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | How much may this cost? (a) a new module `create`, under 75,000 bytes; (b) inside `panel`, whose limit would then go from 579,836 to about 655,000 | (a): measured with phases 1 to 4 done, it has 44,980 bytes, and lacks the page, its document and what the reviews ask for. No limit of today moves, and whoever does not want it does not have it |
| Q2 | Who builds in the new project? (a) one role, `implementer`, for all the code; (b) one for each language, as `INSTALL.md` does | (a): nothing has to be asked or guessed before there is code. What is lost: no role is kept to the folders of one language, and to have one later an agent must add it by hand to `.agents/agentic.json` |
| Q3 | What happens in a folder that iCloud copies? (a) it is said, and the person decides; (b) it is refused | (a): on many Macs it is all of Documents and Desktop. The risk is real: files that appear twice, or leave the disk |
| Q4 | Who makes the first commit? (a) the person, with the command that the page gives; (b) the panel, after a yes | (a): the panel commits nothing anywhere else, and a commit takes the name, the signature and the hooks of the person, which can fail. (b) saves the only step in a terminal |
