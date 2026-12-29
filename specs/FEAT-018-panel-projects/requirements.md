# Requirements — Find and add projects that exist

> Feature FEAT-018. Today a project enters the panel only from a terminal, with `panel --add`. With this feature the person
> does it on the page: they paste the path of a folder, or search inside one and choose. They can also take a project out of
> the list, which deletes nothing. Creating a new project is another feature, FEAT-019; this one is complete without it.
>
> It is built in Python after FEAT-014. Each requirement is written in strict EARS and is verifiable by at least one specific
> test.

## Terms

- **SMFF:** the framework that a project has in its folder `.agents/`. **Panel:** the page on this computer that shows every
  project with SMFF. **Project:** a folder with the file `.agents/agentic.json`.
- **List:** the projects that the person chose to see. It is one file of the person, outside of every project.
- **To look at a folder:** to find out what it is, without changing it. **To search:** to look for projects inside a folder.
- **Copy:** a second folder with the same git repository as a project: a worktree, which is another working folder that git
  makes of a repository, or a clone.
- **Record of the installation:** the file `.harness/installed.json`, which says which files SMFF put in a project. An old
  project may lack it.
- **Order:** a text that the person sends to an agent from the panel (FEAT-014).
- **SMFF checkout:** the folder with the repository of SMFF itself, from which projects are updated.

## Requirements — looking at a folder

### R1 — The person sees what a folder is
- **Pattern:** Event
- WHEN the person gives the path of a folder, the page SHALL show its real path, with every link followed, and what it is, by
  the table "What a folder is" of `design.md`.

### R2 — A path that cannot be used is explained
- **Pattern:** Unwanted
- IF the path is one of the cases of the table "Paths that are refused" of `design.md`, THEN the page SHALL say which case it
  is and what to do, and SHALL NOT offer to add it.

### R3 — A folder that does not answer holds nothing
- **Pattern:** Unwanted
- IF a folder does not answer in 5 seconds, THEN the page SHALL say so, and the panel SHALL go on answering every other
  request.

### R4 — Looking changes nothing and runs nothing
- **Pattern:** Ubiquitous
- To look at a folder or to search, the panel SHALL NOT write in it, run a program or a hook of it, nor obey any setting of
  its git.

### R5 — A trap in the place of a file is not opened
- **Pattern:** Unwanted
- IF a file that the panel must read is a pipe, a device, a link that leaves the folder or larger than its limit, THEN the
  panel SHALL say that it cannot be read, without waiting for it.

## Requirements — searching

### R6 — A search shows the projects inside a folder
- **Pattern:** Event
- WHEN the person searches inside a folder, the page SHALL show the projects under it, and none SHALL enter the list by
  itself.

### R7 — A search has limits and says them
- **Pattern:** Unwanted
- IF a search reaches 20 seconds, 100,000 folders or 100 projects, THEN it SHALL end, and the page SHALL show what it found and
  which limit ended it.

### R8 — A search stays where it was asked
- **Pattern:** Ubiquitous
- A search SHALL NOT follow links, enter another disk, a hidden folder or a folder of packages, nor look inside a project.

### R9 — What could not be searched is said
- **Pattern:** Unwanted
- IF a search cannot enter a folder, THEN it SHALL go on with the others, and the page SHALL name that folder.

### R10 — A dead disk does not stop the panel
- **Pattern:** Unwanted
- IF a search stops answering, THEN 25 seconds after it began the page SHALL show what was found until then and the last
  folder it was in, and the person SHALL be able to search in another place.

### R11 — Copies are kept apart
- **Pattern:** Optional
- WHERE a search finds copies, the page SHALL show how many there are and not mix them with the projects; when the person
  asks, it SHALL show each one with the project that it copies.

## Requirements — adding a project

### R12 — A project is added once
- **Pattern:** Event
- WHEN the person confirms a project that the panel looked at, it SHALL be in the list once, also if it was named through a
  link or with other capital letters.

### R13 — Adding does not touch the project
- **Pattern:** Ubiquitous
- Adding a project SHALL NOT change any file of its folder.

### R14 — The person knows what adding means
- **Pattern:** Event
- WHEN the page asks to confirm that a project is added, it SHALL say that from then on the panel and its orders may run
  programs that the project names, and SHALL show the settings of its git and its git hooks that name a program.

### R15 — Only what was looked at can be added
- **Pattern:** Unwanted
- IF the folder to add is not one that the panel looked at since it started, or is no longer the same folder, THEN the panel
  SHALL refuse and the list SHALL stay as it was.

### R16 — Only this page can ask
- **Pattern:** Unwanted
- IF a request to look or to search lacks what FEAT-014 R3 asks of an action (the secret, the origin, JSON of at most 64 KB),
  THEN it SHALL be refused and nothing SHALL be read.

### R17 — The first project added does not hide the one that was there
- **Pattern:** Optional
- WHERE there is no list, or it is empty, adding a project SHALL also put in the list the project from which the panel was
  started, which was the one shown.

### R18 — A folder without SMFF is not a dead end
- **Pattern:** Optional
- WHERE the folder has no SMFF, the page SHALL say so and give the sentence that asks an agent to install it, with a button to
  copy it, and SHALL NOT offer to add the folder.

### R19 — A project without a record can be added, and what it needs is said
- **Pattern:** Optional
- WHERE a project has no record of its installation, the page SHALL offer to add it and say that, before it can be updated,
  `update-adopt` must run once in a terminal, with the whole command.

### R20 — An installation that is not finished can be added
- **Pattern:** Optional
- WHERE the installation of a project is not finished, the page SHALL offer to add it and say what is left.

## Requirements — taking a project out of the list

### R21 — A project leaves the list and nothing else
- **Pattern:** Event
- WHEN the person confirms that a project leaves the list, the panel SHALL take it out, also if its folder is gone or does not
  answer, and SHALL NOT change or delete any file of it.

### R22 — A project with an order that runs does not leave
- **Pattern:** Unwanted
- IF an order runs in the project, THEN neither the page nor `panel --remove` in a terminal SHALL take it out, and both SHALL
  name the order.

## Requirements — all of it

### R23 — Two changes at once lose nothing
- **Pattern:** Unwanted
- IF two panels, or a panel and a terminal, change the list at the same time, THEN both changes SHALL be in it.

### R24 — The same from a terminal
- **Pattern:** Ubiquitous
- Looking, searching, adding and taking out SHALL each be a command that a person can run in a terminal, with the same
  answer, and the page SHALL show the whole command before it adds or takes out.

### R25 — Still small
- **Pattern:** Ubiquitous
- This feature SHALL add at most 56,000 bytes to the module `panel`, over its size when FEAT-014 ends, and no line of code to
  the core.

### R26 — A page like the others
- **Pattern:** Ubiquitous
- What this feature adds to the page SHALL keep the rules of FEAT-013 R20 for languages, sizes, keyboard, contrast and
  movement.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A project that exists is added from the page, by its path or by a search | R1, R6, R12, R17, R20 |
| The person always knows what happened and what to do | R2, R7, R9, R11, R18, R19 |
| It leaves the list and nothing is deleted | R21, R22 |
| Looking at a folder that is not trusted is safe | R4, R5, R8, R13, R14, R15, R16 |
| A slow or dead disk does not stop the panel | R3, R10 |
| It works from a terminal too, and nothing is lost | R23, R24 |
| SMFF stays small and easy to use | R25, R26 |

## Open questions

None. What had an obvious answer is in "Decisions taken" of `design.md`; the owner can change any of them when approving.
