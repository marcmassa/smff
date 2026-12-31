# Live talks with an agent

A talk is a session with Claude Code or Codex that you follow and answer from the panel, in the view **Talks**. An order is a text with a
limit; a talk goes on until you close it. It spends the quota of your account.

## Start one

1. Press **New talk**, or **Talk to an agent** in a project, a feature, a step, a piece of the map or a change.
2. Choose what it may do and, where there are several, the project, the CLI and the folder. From a change it works in the copy of that change.
3. Look at **What it gets before your message**: where the talk began and, if it may write, the `AGENTS.md` of the project. If that
   changes before you send, nothing is sent and you see it again. Its `@file` is given as `@ file`, for Claude Code would read it without asking.
4. Write what you want and press Enter. Shift + Enter makes another line.

You see what it says, what it runs and each change of a file. What you write while it works waits for the end of its turn: **Send now**
interrupts it, and **Correct** gives the text back. **Stop** ends the turn, not the talk; what it changed stays.

A talk that writes needs its folder for itself: it does not begin while another talk or order that writes has it, nor after an update
that was cut.

## What each permission means

| Permission | Without asking you | It asks you |
|---|---|---|
| **Read** | Reads and searches in its folder | Nothing: the rest is refused |
| **Change files** | Changes files of its folder | Commands, the network, other folders, and the files that decide or approve |
| **Change and check** | The same, and the commands of `quality_checks` as they were when the talk began | The rest |

With the third one **the agent can run any code, by writing it in a test**. With Claude Code, SMFF then also runs the checks of `on-edit`
after each edit, unless they changed since the talk began.

You can give more to a talk that rests: choose it, and look again at what the agent gets.

## When it asks you

The question shows all of it: the command and its folder, or each file with what goes and what comes. It marks words that can do harm, and
says when there are characters that cannot be seen, or when a check changed since the talk began. **Read it to its end**: a yes does nothing
before.

| Key | What it does |
|---|---|
| Y or S | Allows it once |
| T | Allows that same command for the rest of the talk, where it is offered |
| N | Goes to the reason; Enter sends the no, and the agent reads why |
| 1, 2… | Chooses an answer, when it asks you to choose |

**A command that you allow runs as you, and nothing stops what it does then.** When Codex says why it needs a command, your yes can also let
it out of its sandbox: to other files, and to the network.

A question that nobody answers in 30 minutes is refused. A talk that asks, or that ended its turn, is in **Waiting for you**, in Agents and
in the title of the page. **Notify me** adds a notice of your system, without any text of the talk.

## When Codex cannot begin

It needs Codex 0.180.0 or newer. The form says what is wrong:

| What it says | What to do |
|---|---|
| You have rules that let commands run, and your login can be in the keyring | Codex keeps rules in `~/.codex/rules/`, also when you say "do not ask again". Move them away; or put `cli_auth_credentials_store = "file"` in `~/.codex/config.toml` and log in again, and SMFF starts Codex without them |
| Use it once in a terminal | Do that, and come back |
| A rule of this computer lets commands run | It is in `/etc/codex/rules/`: who manages the computer can take it off. Else, give an order |

SMFF does not change your rules or your login. To leave the rules out it makes a folder, `~/.config/smff/codex-…`, with links to yours.
With Codex there are no questions with options, and no checks of `on-edit`.

## Leave it and go on

- **Close the page:** the talk goes on while the panel runs. When the panel ends, its agents end too.
- **Close the talk:** its agent ends and its text stays. It also rests when nobody writes for 30 minutes. Your next message goes on from there.
- **Go on in a terminal:** a talk that rests has the command below its text: `claude --resume` or `codex resume`, with its session.
  **There SMFF asks you nothing**: the permissions and rules of your CLI count.

## Where it is kept, and how to delete it

In `smff/talks/` of the Git folder of the project, only in this computer, and only your account can read it. The newest 50 stay, with at
most 5 MB each. No log or telemetry has its text. **It can have secrets that the agent read.**

To delete one, open it, close it if it is open, press **Delete…** and confirm. The CLI keeps its own copy, in its own folder: delete it there too.

The panel starts `talk` by itself. An answer goes by a pipe that only the panel has, so no command in a terminal gives it.
