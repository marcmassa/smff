# Requirements — A panel over every project

> Feature FEAT-013 from `feature_list.json`. SMFF is installed in several projects of one machine and each keeps its
> own state: to know what is being built, by whom, what is stuck and what waits for a decision, a person opens them
> one by one. This feature adds a local page that shows all of them and how the factory works, and starts to record
> what nothing records today: when a spec is approved, when a phase starts, how each review ends, which sub-agents
> are born and finish, and how each test behaves.
>
> This feature only shows. Deciding and giving orders from the same place is FEAT-014, and changes and pull requests
> FEAT-015; both are built on this one. Each requirement is written in strict EARS and is verifiable by at least one
> specific test.

## Terms

- **Panel:** the module `panel`: a command that serves a page on this machine, and the page.
- **Project:** a folder with `.agents/agentic.json`. The **list** is the set of projects the person chose.
- **Records:** what a project already leaves: `feature_list.json`, `specs/`, `progress/`, its git history, its
  verification results and its activity log.
- **Activity log:** two files per repository, one of events and one of test results, with one JSON object per line. Its
  format is public: any program that builds the project may write it, not only SMFF.
- **Stage:** pending, spec, approval, building, review, verification or `main`, as the table of stages in `design.md`
  defines them; a feature can also be blocked.
- **Session:** a run of an agent CLI that a person or a program started. **Sub-agent:** one that a session started.
- **Checkout:** an SMFF repository: it holds every module and the skeletons, and can update other projects.
- **Main line:** the branch `main`, or else `master`.

## Requirements

### R1 — One command opens it, on this machine only
- **Pattern:** Event
- WHEN `./.agents/bootstrap.sh panel` runs, it SHALL serve the page on `127.0.0.1` alone, print its address and stay
  in the foreground until it is interrupted, leaving no process behind. Neither it nor the page SHALL make a request
  to any other address.

### R2 — It can be carried
- **Pattern:** Ubiquitous
- The panel SHALL need only Python's standard library, git and a browser, with no installation and no build, on macOS,
  Linux and WSL. Its list SHALL be one file that keeps the folders under the person's home relative to it, so that
  the same file serves on another machine; a project that is not there SHALL be shown as absent.

### R3 — The person chooses the projects
- **Pattern:** Optional
- WHERE the person has a list, the panel SHALL show those projects; WHERE there is none, the project it was started
  from. `panel --add <folder>...` and `panel --remove <folder>...` SHALL change the list, and `panel --find <folder>`
  SHALL print the projects under it without adding any. The list SHALL live in the person's configuration folder,
  never in a project.

### R4 — Looking changes nothing and runs nothing
- **Pattern:** Ubiquitous
- To show a project the panel SHALL NOT write in it nor run any file or hook of it. There are two exceptions: a filter
  that its git configuration applies when git compares files, and the export of the checkout itself, which R7 needs. IF
  a project cannot be read, THEN the panel SHALL show it with the reason and SHALL show the others.

### R5 — Every installed version is shown
- **Pattern:** Ubiquitous
- A project of any version, without git, specs, modules or activity log, or whose feature identifiers have another
  form, SHALL be shown with the records it has, including the features that exist only in one of its worktrees.

### R6 — All the projects in one view
- **Pattern:** Ubiquitous
- The first view SHALL show for each project how many features are in each stage and blocked, its last full
  verification, its last commit, its uncommitted files and its commits of the last 14 days. Beside it, one list SHALL
  hold everything that waits for a person in any project: specs without approval, blocked features and a last full
  verification that failed.

### R7 — Whether the framework is up to date
- **Pattern:** Optional
- WHERE the panel is started from a checkout, the first view SHALL say for each project whether its framework is up to
  date with what the checkout's main line exports, or how many files are behind it, and apart from those, how many the
  project changed on its own. Its opening sentence SHALL count the projects up to date and behind. IF the project has no
  record of its installation, THEN it SHALL say so.

### R8 — The path of each feature, now and before
- **Pattern:** Event
- WHEN the person opens a project, the panel SHALL place each feature in its present stage; WHEN they choose a past
  moment or play the history, it SHALL place each one where the records say it was, and show the events up to then.

### R9 — Nothing is invented
- **Pattern:** Unwanted
- IF no record says when or whether something happened, THEN the panel SHALL say that it is not recorded, and SHALL
  mark as deduced any stage, date or link that it takes from other facts.

### R10 — What happens is recorded
- **Pattern:** Optional
- WHERE a project has `insight` and has not turned the activity log off, each command in the table of events of
  `design.md` SHALL add its line to the log. A line SHALL hold only identifiers, counts, states, times, names of
  checks and tests, and the name of the worktree's folder. Neither of its two files SHALL exceed 2 MB, dropping its
  oldest lines. IF it cannot be written, THEN the command SHALL give the same result as without it.

### R11 — Other programs can write the same log
- **Pattern:** Ubiquitous
- `.agents/schemas/activity.json` and `docs/telemetry.md` SHALL define the format, its events and where the file is.
  The panel SHALL show the lines of any writer the same way, and SHALL skip and count the lines, events and versions
  it does not know.

### R12 — Nothing more leaves the machine
- **Pattern:** Ubiquitous
- Telemetry SHALL send the same events and properties as before this feature, and the activity log SHALL NOT be sent
  anywhere.

### R13 — Sub-agents are recorded where the CLI tells it
- **Pattern:** Optional
- WHERE the CLI of a project gives an event when a session or a sub-agent starts and ends, its adapter SHALL record
  each one with an identifier, its type and its session, and SHALL NOT keep what they were told or answered nor
  change how they work. The capability table SHALL say which CLIs do it.

### R14 — The swarm, now and before
- **Pattern:** State
- WHILE a session or a sub-agent works in a listed project, the panel SHALL show it in one view for all the projects,
  joined to its session; WHEN it finishes, it SHALL be seen to finish and leave. The person SHALL be able to choose
  any of the last 14 days, play it, and see for each sub-agent its type, its start, its duration and the feature,
  when a record joins them. IF its end is not recorded, THEN it SHALL NOT be shown as working after its session ends
  or after 12 hours.

### R15 — It is live
- **Pattern:** State
- WHILE the page is open, it SHALL show a change in a listed project within 5 seconds without a reload, and the panel
  SHALL NOT read again the history of a project that has not changed. It SHALL show the full verification that is
  running and its time so far.

### R16 — Measures that say where they come from
- **Pattern:** Ubiquitous
- For each project the panel SHALL show the measures of the table in `design.md`. Each one SHALL name its record, and
  since when there is one, and each chart SHALL have the same data as a table.

### R17 — How efficient and how good the tests are
- **Pattern:** Optional
- WHERE a project declares where its test reports are, in JUnit format, each run of `check.sh`, also the one of a full
  verification, SHALL add to the log, for each suite, how many tests ran, failed and were skipped, its time, its ten
  slowest tests and the names of those that failed. With them the panel SHALL show the time of the tests and where it
  goes, the tests that gave two results on the same code, the requirements with a test, the defects fixed after the
  first feature was closed and, when a tool writes them, the seeded faults that the tests caught.

### R18 — The factory itself, drawn
- **Pattern:** Ubiquitous
- The panel SHALL draw the core and each module of the catalogue with areas in proportion to its size on disk,
  saying which ones the project has, and SHALL show step by step who takes part in five moments: a new feature, a
  phase, a review, a merge and a fix. A module added to the catalogue SHALL appear without a change in the panel.

### R19 — Only this page can read
- **Pattern:** Unwanted
- IF a request for data lacks the secret of this run, or any request comes with another host or origin, THEN the panel
  SHALL answer 403. Text that comes from a project SHALL reach the page only as text, never as markup.

### R20 — Easy to look at and to use
- **Pattern:** Ubiquitous
- The page SHALL follow the visual rules of `design.md`, in light and dark, in Spanish and English by the browser's
  language, from 360 to 1920 px wide without scrolling the page sideways. Everything SHALL work with the keyboard,
  with contrast of at least 4.5:1 for text, without movement when the system asks for less, and never with colour
  alone as the signal.

### R21 — A module like the others
- **Pattern:** Ubiquitous
- `panel` SHALL be a module of the catalogue of at most 360 KB; the core and every other module SHALL work without
  it, and a project SHALL NOT need it to appear in the panel of another. `/init` SHALL NOT recommend it for a project
  that another panel can show.

### R22 — Agents can leave a report
- **Pattern:** Event
- WHEN `./.agents/bootstrap.sh report <file.md>` runs in a project with `insight`, it SHALL keep a copy of the text beside
  the activity log, with its title, its author, its time and, when given, its feature and a question for the person. A
  report SHALL NOT exceed 512 KB, only the newest 50 of each repository SHALL be kept, and none SHALL leave the machine.

### R23 — Reports and specs are read in the panel
- **Pattern:** Event
- WHEN a report arrives in a listed project, the panel SHALL show it within 5 seconds as not read; one with a question
  SHALL also be in the list of what waits for a person until they mark it as answered. The panel SHALL show each
  report, and the requirements, design and tasks of each feature, as a formatted document: headings with an index, lists,
  tables, code and links. It SHALL NOT load an image, and SHALL open a link only when the person clicks it.

### R24 — Who works now, in one project or in several
- **Pattern:** State
- WHILE sessions or sub-agents work in the listed projects, the person SHALL be able to see those of one project, of the ones
  they choose or of all, each one once, in the project it works on. WHERE a record joins it to a feature, the page SHALL
  show that feature, the phase it builds and how many of its tasks are done. The view of the projects SHALL say how many
  work in each one, and SHALL open them.

### R25 — No agent goes unseen in silence
- **Pattern:** State
- WHERE the CLI of a project gives an event when a session begins and ends a turn of work, its adapter SHALL record both, as
  R13 says for its start and end, and nothing of what was asked or answered. WHILE none of its turns is open, that session
  SHALL NOT count as working. A session whose start was not recorded SHALL count from its first recorded turn.
- WHERE a listed project uses a CLI whose sessions are not recorded, the panel SHALL say which one, the reason when it is known, and
  what to do.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| One place to see every project of this machine | R1, R3, R5, R6 |
| Whether each project has the framework up to date | R7 |
| It shows how the factory works, now and over time | R8, R9, R10, R15, R16, R18 |
| Sub-agents are seen as they are born and finish | R13, R14, R24, R25 |
| Efficiency and quality of the tests | R16, R17 |
| A project with its own way of building appears too | R5, R11 |
| Nothing leaves the machine and nothing is put at risk | R1, R4, R12, R13, R19 |
| What agents report, and the specs, are read there with format | R22, R23 |
| Portable, modern, clear and usable by anyone | R2, R18, R20 |
| SMFF stays small | R21 |
