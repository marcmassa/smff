//! The command `order`: it begins an order or continues one, or stops it.
use std::fs::File;
use std::io::IsTerminal;
use std::os::fd::{AsFd, OwnedFd};
use std::os::unix::fs::FileTypeExt;
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};

use base::chars::{is_mark, is_printable};
use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value};
use base::text::{from_os, path};
use flow::creation;
use held::guard::{closed, ready};
use held::steps::no_wait;
use kernel::events::Kind;
use kernel::git_state;
use kernel::optional::installed;
use rustix::event::PollFlags;
use rustix::io::Errno;

use crate::args::{Asked, USAGE};
use crate::changed::{forget_note, head, made, note, start, top};
use crate::cli::{Cli, Session, Talk};
use crate::copies::{copies, resolved, shared};
use crate::end::now;
use crate::follow::Order;
use crate::new::{Before, Pieces, whole};
use crate::not;
use crate::place::{Id, Orders};
use crate::program::{BEFORE, Programs};
use crate::record::{MINUTES, May, Record, Root, or_null, word};
use crate::said::tell;
use crate::shown::Shown;
use crate::steps::{Signals, listen};
use crate::stop::{followed, stop, unknown};
use crate::{complain, in_order, left, sys};

/// Bytes of the text of an order, and of what was shown before it.
const TEXT: usize = 512 * 1024;
const HEADER: usize = 1 << 16;
/// Seconds between two looks at the signals.
const STEP: f64 = 0.2;

/// 0: it ended well, or it has ended. 1: it did not, or something may run. 2: nothing began, or it is not known.
pub fn serve(args: &[String], pieces: Option<&dyn Pieces>) -> Found<u8> {
    let done = Asked::read(args).and_then(|asked| match &asked.stop {
        _ if asked.help => {
            print!("{USAGE}");
            Ok(true)
        }
        Some(order) => ends(&asked, order),
        None => begins(&asked, pieces),
    });
    match done {
        Ok(well) => Ok(u8::from(!well)),
        Err(error) => {
            let code = if matches!(error, Trouble::Late(_)) { 1 } else { 2 };
            complain(error);
            Ok(code)
        }
    }
}

/// The programs for a folder. If this process has some of the project in its `PATH`, this same command takes its place without them.
/// Nothing of the input is read before.
fn programs(folder: &Path, asked: &Asked) -> Found<Programs> {
    let programs = Programs::of(folder)?;
    let Some(mut again) = programs.again()? else { return Ok(programs) };
    // It is looked for with the `PATH` that was given, which says that it is in the project and not that it is nowhere.
    let continued = || -> Found<Cli> {
        let orders = Orders::required(&shared(&resolved(folder))?.1)?;
        Cli::new(orders.find(asked.resume.as_deref().unwrap_or_default())?.1.get("cli").text().unwrap_or_default())
    };
    if let Some(cli) = asked.cli.or_else(|| continued().ok()) {
        programs.found(cli.as_str())?;
    }
    Err(again.exec().into())
}

fn place(folder: &Path, programs: &Programs) -> Found<(PathBuf, PathBuf, PathBuf)> {
    if programs.found("git")?.is_none() {
        return wrong("an order needs Git, and it is not in PATH");
    }
    let root = top(&resolved(folder))?;
    let Some(common) = git_state::common_folder(&root)? else { return not(root, "has no Git folder") };
    let main = git_state::repository(&root, Some(&common))?;
    Ok((root, common, main))
}

/// The pipe that ends the order when it closes, by the number that this process was given.
fn pipe(handle: i32) -> Found<OwnedFd> {
    let file = if handle > 2 { File::open(format!("/dev/fd/{handle}")).ok() } else { None };
    let kind = file.as_ref().and_then(|file| file.metadata().ok()).map(|said| said.file_type());
    match file {
        Some(file) if kind.is_some_and(|kind| kind.is_fifo() || kind.is_socket()) => Ok(file.into()),
        _ => wrong("--until-closed is not the handle of a pipe that this process was given"),
    }
}

/// What comes by standard input: at most `most` bytes, and one more when there is more.
fn input(most: usize, signals: &Signals) -> Found<Vec<u8>> {
    let from = std::io::stdin();
    let (mut said, mut part) = (Vec::new(), vec![0; 1 << 16]);
    while said.len() <= most {
        if signals.came() {
            return wrong(BEFORE);
        }
        let [is] = ready([Some((from.as_fd(), PollFlags::IN))], STEP);
        if is {
            match rustix::io::read(&from, &mut part) {
                Ok(0) => break,
                Ok(size) => said.extend_from_slice(&part[..size]),
                Err(Errno::INTR | Errno::AGAIN) => (),
                error => drop(sys(error)?),
            }
        }
    }
    said.truncate(most + 1);
    Ok(said)
}

fn told(asked: &Asked, signals: &Signals) -> Found<(Shown, Vec<u8>)> {
    if std::io::stdin().is_terminal() {
        eprintln!("order: write the text, and then Ctrl-D in a line of its own");
    }
    let (shown, text) =
        if asked.shown { Shown::read(input(TEXT + HEADER, signals)?)? } else { (Shown::Nothing, input(TEXT, signals)?) };
    if text.len() > TEXT {
        return wrong(format!("the text has more than {} KB", TEXT / 1024));
    }
    // What is not seen, a CLI may take away.
    let seen = |one: &char| is_printable(*one) && *one != ' ' && !is_mark(*one);
    match std::str::from_utf8(&text).ok().and_then(|said| said.chars().find(seen)) {
        Some(first @ ('/' | '!')) => wrong(format!(
            "the text begins with `{first}`: a CLI can take it as a command of its own. Write a word before it: About {first}…"
        )),
        Some(_) if !text.contains(&0) => Ok((shown, text)),
        _ => wrong("the text of the order comes by standard input, in UTF-8, and is not empty"),
    }
}

fn prior(orders: &Orders, name: &str) -> Found<(Id, Record, Session)> {
    let (id, record) = orders.find(name)?;
    if followed(orders, &id, Ok(&record))?.is_some() {
        return wrong(format!("{name} still runs"));
    }
    let Some(session) = record.session() else { return wrong(format!("{name} has no session to continue")) };
    Ok((id, record, session))
}

fn begins(asked: &Asked, pieces: Option<&dyn Pieces>) -> Found<bool> {
    if in_order() {
        return wrong("this is inside an order, and only the person begins one");
    }
    let panel = asked.panel.map(pipe).transpose()?;
    panel.as_ref().map(no_wait).transpose()?;
    let given = path(asked.folder());
    let mut programs = programs(&given, asked)?;
    let signals = listen()?;
    let gone = || signals.came() || closed(panel.as_ref());
    let (shown, text) = told(asked, &signals)?;
    let (mut root, common, main) = place(&given, &programs)?;
    let me = i64::from(std::process::id());
    let Some(since) = git_state::process_start(me)? else {
        return wrong("`ps` does not say when a process began, so nothing could be stopped safely");
    };

    let first = asked.resume.as_deref().map(|name| prior(&Orders::required(&common)?, name)).transpose()?;
    let (cli, may, minutes) = match (&first, asked.cli, asked.may) {
        (Some((id, record, _)), ..) => {
            let cli = Cli::new(record.get("cli").text().unwrap_or_default());
            let cli = cli.or_else(|_| wrong(format!("the record of {id} does not say its CLI")))?;
            (cli, record.permission(asked.may)?, asked.minutes.map_or_else(|| record.minutes(), Ok)?)
        }
        (None, Some(cli), Some(may)) => (cli, may, asked.minutes.unwrap_or(MINUTES)),
        _ => return wrong("give --cli and --may"),
    };
    if let Some((id, record, _)) = &first {
        shown.prior(id, record)?;
        root = match record.root(&common)? {
            Root::Here(root) => root,
            Root::Gone(root) => return not(root, "is not a folder"),
        };
        programs = Programs::of(&root)?;
        if programs.again()?.is_some() {
            return wrong(format!("PATH has a folder of {}. Give --folder={0}", root.display()));
        }
    }
    shown.folder(&root)?;
    let new = asked.new || first.as_ref().is_some_and(|(_, record, _)| *record.get("new") == Value::Bool(true));
    let before = if new {
        let Some(pieces) = pieces else {
            return wrong("this program cannot make a new feature yet: it has no `brief` nor `spec-check`");
        };
        let first = match &first {
            Some((id, record, _)) => Some((record, Orders::required(&common)?.read(id, "tools")?)),
            None => None,
        };
        Some(Before::new(&root, first, pieces)?)
    } else {
        None
    };
    let text = if let (true, Some(before)) = (asked.new, &before) {
        let brief = before.pieces.brief(&root)?;
        shown.brief(&brief)?;
        whole(&text, &brief)
    } else {
        text
    };
    shown.prompt(&text)?;
    let checked = programs.usable(cli, may, new, &gone)?;
    shown.program(&checked)?;

    let orders = Orders::make(&common)?;
    abandoned(&orders, &root)?;
    let (session, feature, continues) = match &first {
        Some((id, record, session)) => {
            (Some(session.clone()), Some(record.get("feature").clone()).filter(|one| Kind::Word.holds(one)), Some(id.as_str()))
        }
        None => (cli.session()?, asked.feature.as_ref().map(word), None),
    };
    let id = orders.begin()?;
    let mut turn = None;
    let make = || -> Found<Record> {
        turn = Some(orders.lock(&root, id.as_str(), may, &copies(&root)?)?);
        let start = start(&root)?;
        let folder = if resolved(&root) == resolved(&main) { ".".into() } else { from_os(root.as_os_str()) };
        let mut fields: Vec<(String, Value)> = ["child", "to", "why", "code", "files", "report", "added", "moved", "spec"]
            .map(|name| (name.into(), Value::Null))
            .into();
        let known = [
            ("id", word(id.as_str())),
            ("cli", word(cli.as_str())),
            ("folder", word(folder)),
            ("feature", feature.unwrap_or(Value::Null)),
            ("may", word(may.as_str())),
            ("new", Value::Bool(new)),
            ("session", or_null(session.as_ref().map(Session::as_str))),
            ("commit", or_null(head(&root)?)),
            ("pid", Value::Int(me)),
            ("since", word(since)),
            ("from", word(now()?)),
            ("result", word("running")),
            ("continues", or_null(continues)),
            ("minutes", if minutes.fract() == 0.0 { Value::Int(minutes as i64) } else { Value::Float(minutes) }),
            ("more", Value::Int(0)),
            ("answer", Value::Bool(false)),
        ];
        fields.extend(known.map(|(name, said)| (name.into(), said)));
        if may == May::Write {
            fields.extend(creation::keep(&made()?, &common, id.as_str())?.map(|digest| ("creation".into(), word(digest))));
            if orders.held("create")? {
                return wrong("`create` works in this repository");
            }
        }
        let record = Record::new(Value::Dict(fields))?;
        orders.write(&id, "text", &text)?;
        orders.write(&id, "start", start.to_json().as_bytes())?;
        if may == May::Write {
            left::begin(&orders, &id, &root, new)?;
        }
        if let Some(before) = &before {
            orders.write(&id, "tools", before.tools.to_json().as_bytes())?;
        }
        orders.save(&id, &record)?;
        checked.same()?;
        if gone() {
            return wrong(BEFORE);
        }
        note(&id, &root)?;
        Ok(record)
    };
    let made = make();
    let (record, turn) = match (made, turn) {
        (Ok(record), Some(turn)) => (record, turn),
        (made, turn) => {
            // Nothing of it stays.
            let _ = orders.forget(&id);
            if let Some(turn) = turn {
                creation::forget(&common, id.as_str())
                    .and(left::forget(&orders, &id))
                    .and_then(|()| forget_note(&id))
                    .unwrap_or_else(complain);
                turn.free()?;
            }
            return made.and_then(|_| wrong("the folder has no turn"));
        }
    };

    let talk = match (&first, &session) {
        (Some(_), Some(session)) => Talk::Goes(session),
        (_, session) => Talk::Begins(session.as_ref()),
    };
    let stopped = || signals.came();
    let order = Order { orders: &orders, id: &id, record, root: &root, turn, panel, stopped: &stopped, text, new: before };
    let (mut record, well) = match order.run(&checked, talk, &mut |record| tell(&orders, &id, record, asked.json, false)) {
        Ok(done) => done,
        Err(error) => {
            complain(error); // it had begun
            return Ok(false);
        }
    };
    if record.get("answer").is_true() {
        match report(&orders, &id, &record, &root, pieces) {
            Ok(with) => record = with,
            Err(error) => complain(format!("its answer is not among the reports: {error}")),
        }
    }
    tell(&orders, &id, &record, asked.json, true);
    let _ = orders.prune(); // the next order looks again
    Ok(well)
}

/// Says when nobody follows the order that has the turn of a folder. That it has it is said later, by who asks for the turn.
fn abandoned(orders: &Orders, root: &Path) -> Found<()> {
    let Some(holder) = orders.holder(root)? else { return Ok(()) };
    let Ok((id, record)) = orders.find(&holder.who) else { return Ok(()) };
    if followed(orders, &id, Ok(&record))?.is_none() {
        unknown(&id, &record)?;
        complain(format!("nobody follows {id}. To end what is left of it: --stop={id}"));
    }
    Ok(())
}

fn report(orders: &Orders, id: &Id, record: &Record, root: &Path, pieces: Option<&dyn Pieces>) -> Found<Record> {
    let text = orders.answer(id)?;
    let kept = match pieces {
        _ if text.trim().is_empty() => None,
        Some(pieces) => pieces.keep(root, &text, record)?,
        None if installed(root, "insight")? => return wrong("this program does not have `report` yet"),
        None => None,
    };
    let Some(name) = kept else { return Ok(record.clone()) };
    let record = record.clone().with([("report", word(name))])?;
    orders.save(id, &record)?;
    Ok(record)
}

fn ends(asked: &Asked, order: &str) -> Found<bool> {
    let given = path(asked.folder());
    programs(&given, asked)?;
    let signals = listen()?;
    let shown = if asked.shown { Shown::read(input(HEADER, &signals)?)?.0 } else { Shown::Nothing };
    let (root, common) = shared(&resolved(&given))?;
    let orders = Orders::required(&common)?;
    let id = Id::new(order)?;
    shown.folder(&root)?;
    shown.stop(&orders, &id)?;
    let (record, over) = stop(&orders, &id, &|| signals.came())?;
    tell(&orders, &id, &record, asked.json, false);
    Ok(over)
}
