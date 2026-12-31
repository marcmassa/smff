//! The command `talk`: it begins a talk or continues one, and follows it; or it deletes one.
//!
//! The first line of its input is the first message. Once the CLI works, it says the name of the talk in a line of JSON.
use std::fs::File;
use std::io::Write;
use std::os::fd::{AsFd, OwnedFd};
use std::os::unix::fs::FileTypeExt;
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::order_guard;
use base::text::{cut, from_os, path, quoted, visible};
use flow::creation;
use held::changed::{forget_note, head, made, note, top};
use held::copies::{copies, resolved};
use held::guard::{closed, ready, take};
use held::place::{Id, Orders};
use held::processes::Tree;
use held::record::{Record, Root, dict, or_null, word};
use held::steps::{Signals, listen, no_wait};
use held::turn::{self, Turn};
use held::{complain, in_order, left, not};
use kernel::events::Kind;
use kernel::git_state;
use orders::cli::{Cli, Session};
use orders::help::has;
use orders::program::{Print, Programs};
use rustix::event::PollFlags;

use crate::Talks;
use crate::ask::Asks;
use crate::ask_hook::settings;
use crate::channel::Channel;
use crate::claude::{self, Claude};
use crate::codex::{self, Codex};
use crate::codex_home;
use crate::end::{delete, hold, prune};
use crate::follow::{Follow, Works};
use crate::lines::{Lines, now};
use crate::may::May;
use crate::may_checks::{self, Checks};
use crate::pipes::Pipes;
use crate::told::{LINE, Told};

const USAGE: &str =
    "usage: talk --cli=claude|codex --may=read|write|checks [--folder=<folder>] [--feature=<ID>] [--step=<step>] [--until-closed=<fd>]
       talk --resume=<id> [--may=read|write|checks] [--folder=<folder>] [--until-closed=<fd>]
       talk --delete=<id> [--folder=<folder>]
What the person does comes by standard input, in lines of JSON, and its end is the end of the talk.
";
const STEP: f64 = 0.2;
const TITLE: usize = 100;
const ENDED: &str = "it was ended before it began";

#[derive(Default)]
struct Asked {
    folder: Option<String>,
    cli: Option<Cli>,
    may: Option<May>,
    feature: Option<String>,
    step: Option<String>,
    resume: Option<String>,
    delete: Option<String>,
    panel: Option<i32>,
}

impl Asked {
    fn read(args: &[String]) -> Found<Self> {
        let mut asked = Self::default();
        for arg in args {
            let Some((name, value)) = arg.split_once('=').filter(|(_, value)| !value.is_empty()) else {
                return wrong(format!("{} is not an option of talk, or it needs a value", quoted(arg)));
            };
            let text = Some(value.to_owned());
            match name {
                "--folder" => asked.folder = text,
                "--root" => asked.folder = asked.folder.or(text),
                "--cli" => asked.cli = Some(Cli::new(value)?),
                "--may" => asked.may = Some(May::new(value)?),
                "--feature" | "--step" if !Kind::Word.holds(&word(value)) => return wrong(format!("{name} takes a name")),
                "--feature" => asked.feature = text,
                "--step" => asked.step = text,
                "--resume" => asked.resume = text,
                "--delete" => asked.delete = text,
                "--until-closed" => asked.panel = Some(value.parse().or_else(|_| wrong("--until-closed takes a number"))?),
                _ => return wrong(format!("{} is not an option of talk", quoted(name))),
            }
        }
        let begins = asked.cli.is_some() && asked.may.is_some();
        if usize::from(begins) + usize::from(asked.resume.is_some()) + usize::from(asked.delete.is_some()) != 1 {
            return wrong("give --cli and --may, or --resume, or --delete");
        }
        Ok(asked)
    }
}

/// 0: the talk rests, and it can be continued. 2: nothing began, or how it ended could not be written.
pub fn serve(args: &[String], rests: Duration) -> Found<u8> {
    if args.iter().any(|arg| arg == "--help") {
        print!("{USAGE}");
        return Ok(0);
    }
    let asked = Asked::read(args)?;
    if in_order() {
        return wrong("this is inside an order or a talk, and only the person begins one");
    }
    let given = path(asked.folder.as_deref().unwrap_or("."));
    let programs = Programs::of(&given)?;
    if let Some(mut again) = programs.again()? {
        return Err(again.exec().into()); // without what the project has in PATH
    }
    let root = top(&resolved(&given))?;
    let Some(common) = git_state::common_folder(&root)? else { return not(root, "has no Git folder") };
    if let Some(name) = &asked.delete {
        return delete(&common, name).map(|()| 0);
    }
    begins(&asked, &root, &common, rests).map(|()| 0)
}

/// The pipe whose end is that of the panel, by the number that this process was given.
fn pipe(handle: i32) -> Found<OwnedFd> {
    let file = if handle > 2 { File::open(format!("/dev/fd/{handle}")).ok() } else { None };
    let is = |file: &File| file.metadata().is_ok_and(|said| said.file_type().is_fifo() || said.file_type().is_socket());
    match file.filter(is) {
        Some(file) => {
            no_wait(&file)?;
            Ok(file.into())
        }
        None => wrong("--until-closed is not the handle of a pipe that this process was given"),
    }
}

/// The first message, and what came after it.
fn first(told: &OwnedFd, gone: &dyn Fn() -> bool) -> Found<(String, String, Vec<u8>)> {
    let mut line = Vec::new();
    let end = loop {
        if let Some(end) = line.iter().position(|byte| *byte == b'\n') {
            break end + 1;
        }
        if gone() || line.len() > LINE {
            return wrong(if line.len() > LINE { "the first message is too long" } else { ENDED });
        }
        if ready([Some((told.as_fd(), PollFlags::IN))], STEP) == [true] {
            match take(told) {
                Some(more) => line.extend(more),
                None => return wrong(ENDED),
            }
        }
    };
    let rest = line.split_off(end);
    match Told::read(&line)? {
        Told::Say { text, given, .. } => Ok((text, given, rest)),
        _ => wrong("a talk begins with a message"),
    }
}

/// What the help of a CLI does not have for a talk.
pub fn lacks(cli: Cli, said: &str) -> Vec<&'static str> {
    without(if cli == Cli::Claude { claude::NEEDS } else { codex::NEEDS }, said)
}

fn without(needs: &'static str, said: &str) -> Vec<&'static str> {
    let has = |need: &&str| {
        let (option, value) = need.split_once('=').map_or((*need, None), |(option, value)| (option, Some(value)));
        has(said, option, value)
    };
    needs.split_whitespace().filter(|need| !has(need)).collect()
}

/// Where a CLI is, when it has all that a talk needs.
fn usable(programs: &Programs, cli: Cli, stopped: &dyn Fn() -> bool) -> Found<(PathBuf, Print)> {
    let name = cli.as_str();
    let Some(place) = programs.found(name)? else {
        return wrong(format!("{name} is not installed: it is in no whole folder of PATH out of the project"));
    };
    let print = Print::of(&place)?;
    let said = programs.help(&place, cli.help(), stopped)?;
    let mut lost = lacks(cli, &said);
    if cli == Cli::Codex && lost.is_empty() {
        lost = without(codex::SERVES, &programs.help(&place, &["app-server", "--help"], stopped)?);
    }
    if stopped() {
        return wrong(ENDED);
    }
    if lost.is_empty() {
        Ok((place, print))
    } else {
        wrong(format!("this version of {name} cannot hold a talk: its help does not have {}. Give it an order", lost.join(", ")))
    }
}

/// The talk that is continued, held, once nothing of before runs.
fn prior(talks: &Talks, name: &str) -> Found<(Id, Record, Turn)> {
    let (id, _) = talks.find(name)?;
    let own = hold(talks, &id)?;
    if !Tree::new(None, &id, talks.common()).end(&mut || ()) {
        return wrong(format!("something of {id} still runs, and it could not be ended"));
    }
    let record = talks.record(&id)?;
    Ok((id, record, own))
}

/// What a talk that writes notes before its CLI, as an order does: its approvals, a creation and what Git would run.
fn writes(orders: &Orders, common: &Path, id: &Id, root: &Path) -> Found<Option<String>> {
    if orders.held("create")? {
        return wrong("`create` works in this repository");
    }
    let kept = creation::keep(&made()?, common, id.as_str())?;
    left::begin(orders, id, root, false)?;
    note(id, root)?;
    Ok(kept)
}

/// Before the CLI: the record, the session and whether the CLI has it, the lines, and the gate with its settings.
type Made<'a> = (Record, Session, bool, Lines<'a>, (Asks, String));

fn begins(asked: &Asked, given: &Path, common: &Path, rests: Duration) -> Found<()> {
    let signals: Signals = listen()?;
    let panel = asked.panel.map(pipe).transpose()?;
    let told = std::io::stdin().as_fd().try_clone_to_owned()?;
    no_wait(&told)?;
    let gone = || signals.came() || closed(panel.as_ref());
    let (message, seen, said) = first(&told, &gone)?;

    let (talks, orders) = (Talks::make(common)?, Orders::make(common)?);
    let prior = asked.resume.as_deref().map(|name| prior(&talks, name)).transpose()?;
    let root = match &prior {
        None => given.to_owned(),
        Some((_, record, _)) => match record.root(common)? {
            Root::Here(root) => root,
            Root::Gone(root) => return not(root, "is not a folder"),
        },
    };
    let programs = Programs::of(&root)?;
    if programs.again()?.is_some() {
        return wrong(format!("PATH has a folder of {}. Give --folder={0}", root.display()));
    }
    let (cli, may) = match (&prior, asked.cli, asked.may) {
        (None, Some(cli), Some(may)) => (cli, may),
        (Some((id, record, _)), _, may) => {
            let may = match (may, record.get("may").text()) {
                (Some(may), _) => may,
                (None, Some("read")) => May::Read,
                // What may write can write its own record too: only the person gives it again.
                _ => return wrong(format!("{id} could write: say --may too")),
            };
            (Cli::new(record.get("cli").text().unwrap_or_default())?, may)
        }
        _ => return wrong("give --cli and --may"),
    };
    let (program, print) = usable(&programs, cli, &gone)?;
    let home = if cli == Cli::Codex { codex_home::own(&root)? } else { None };
    let me = i64::from(std::process::id());
    let since = git_state::process_start(me)?;

    let new = prior.is_none();
    let (id, before, own) = match prior {
        Some((id, record, own)) => (id, Some(record), own),
        None => {
            let id = talks.begin()?;
            let own = hold(&talks, &id)?;
            (id, None, own)
        }
    };
    let mut turn = None;
    let make = || -> Found<Made> {
        let mut creation = None;
        if may.writes() {
            // What a talk left for Git to run is refused before its note is written again.
            order_guard::check(&order_guard::notes()?, &from_os(root.as_os_str()), &git_state::runs(&[&root])?)?;
            turn = Some(orders.lock(&root, id.as_str(), turn::May::Write, &copies(&root)?)?);
            creation = writes(&orders, common, &id, &root)?;
        }
        let known = before.as_ref().is_some_and(|record| record.get("known").is_true());
        let session = match before.as_ref().map(Record::session) {
            Some(Some(session)) => session,
            Some(None) => return wrong(format!("{id} has no session to continue")),
            None => Session::fresh()?,
        };
        let record = match before {
            Some(record) => record,
            None => Record::new(dict([
                ("id", word(id.as_str())),
                ("cli", word(cli.as_str())),
                ("session", word(session.as_str())),
                ("folder", word(from_os(root.as_os_str()))),
                ("feature", or_null(asked.feature.as_ref())),
                ("step", or_null(asked.step.as_ref())),
                ("title", word(cut(&visible(message.trim(), false), TITLE))),
                ("begun", now()?),
                ("known", Value::Bool(false)),
                ("waits", Value::List(Vec::new())),
                ("result", word("running")),
                ("pid", Value::Int(me)),
            ]))?,
        };
        let record = record.with([
            ("may", word(may.as_str())),
            ("state", word("works")),
            ("at", now()?),
            ("result", word("running")),
            ("pid", Value::Int(me)),
            ("since", or_null(since)),
            ("child", Value::Null),
            ("question", Value::Null),
            ("why", Value::Null),
            ("to", Value::Null),
            ("commit", or_null(head(&root)?)),
            ("creation", or_null(creation)),
        ])?;
        let asks = Asks::new(id.as_str(), &root, may, Checks::of(&id, &root, new, may)?);
        let settings = settings(may, &root, asks.checks())?;
        let gate = (asks, settings);
        talks.save(&id, &record)?;
        let lines = Lines::open(&talks, &id)?;
        if Print::of(&program)? != print || gone() {
            return wrong(if gone() { ENDED } else { "the CLI changed after it was looked at. Begin again" });
        }
        Ok((record, session, known, lines, gate))
    };
    let (record, session, known, lines, (asks, settings)) = match make() {
        Ok(made) => made,
        Err(error) => {
            undo(&talks, &orders, &id, new, turn)?;
            return Err(error);
        }
    };

    let mut command = Command::new(&program);
    let channel: Box<dyn Channel> = if cli == Cli::Claude {
        command.args(claude::words(&session, known, may, &settings));
        Box::new(Claude::new(session, record.get("used")))
    } else {
        command.args(codex::words(&root, home.is_some()));
        Box::new(Codex::new(&root, may, known.then_some(session), home.is_some()))
    };
    command.env_clear().envs(programs.environment(id.as_str()));
    command.envs(home.map(|home| ("CODEX_HOME", home)));
    command.env("CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR", "1"); // each command begins in the folder that is shown
    // One that reads has only its own turn: it takes the folder from nobody.
    let (turn, _own) = match turn {
        Some(turn) => (turn, Some(own)),
        None => (own, None),
    };
    let stopped = || signals.came();
    let follow = Follow {
        talks: &talks,
        id: &id,
        record,
        root: &root,
        may,
        channel,
        asks,
        lines,
        pipes: Pipes { told: Some(told), said, ..Pipes::default() },
        panel,
        stopped: &stopped,
        rests,
        quiet: Instant::now(),
        parted: Instant::now(),
        now: Works::default(),
    };
    follow.run(turn, &command, (&message, &seen), &mut || {
        let mut out = std::io::stdout();
        let _ = writeln!(out, "{}", dict([("id", word(id.as_str()))]).to_json()).and_then(|()| out.flush());
    })?;
    let _ = prune(&talks, &id); // the next talk looks again
    Ok(())
}

/// Nothing stays of what did not begin, but the text of one that was there.
fn undo(talks: &Talks, orders: &Orders, id: &Id, new: bool, turn: Option<Turn>) -> Found<()> {
    if let Some(turn) = turn {
        creation::forget(talks.common(), id.as_str())
            .and(left::forget(orders, id))
            .and_then(|()| forget_note(id))
            .unwrap_or_else(complain);
        turn.free()?;
    }
    if new {
        may_checks::forget(id);
        return talks.forget(id);
    }
    let record = talks.record(id)?;
    if record.running() {
        talks.save(id, &record.with([("result", word("over")), ("state", word("rests"))])?)?;
    }
    Ok(())
}
