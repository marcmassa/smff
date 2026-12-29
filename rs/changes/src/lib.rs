//! `changes`: what waits outside the main line, looked at without running anything that another wrote (FEAT-015).
//!
//! The command works in a process of its own, in a group of its own. That one looks at whether who asked is still there: with no
//! handler of signals, a Ctrl-C, a closed terminal or even a `kill -9` stops each Git and deletes the temporary folder.
use std::io::{self, BufWriter, StdoutLock, Write, stdout};
use std::os::unix::process::{CommandExt, parent_id};
use std::path::PathBuf;
use std::process::{Command, Stdio, exit, id};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::thread;
use std::time::Duration;

use base::error::{Found, wrong};
use base::text::{path, shown, visible};
use kernel::safe_fs::Name;

use crate::first::First;
use crate::git::seen;
use crate::list::Project;
use crate::next::Next;
use crate::remarks::Remarks;
use crate::save::Refused;
use crate::state::States;

pub mod aside;
mod first;
mod git;
mod ignored;
mod inner;
mod line;
pub mod list;
pub mod look;
mod next;
mod place;
mod remarks;
mod said;
mod save;
mod show;
pub mod state;
pub mod tree;
mod way;

const USAGE: &str = "Usage: ./.agents/bootstrap.sh changes [<name> [--diff [--file=<path>]] [--with=<path>]]
       ./.agents/bootstrap.sh changes <name> --save=<tree> [--with=<path>] < message
       ./.agents/bootstrap.sh changes <name> --say [--file=<path> --line=<number>] [--by=<who>] < text
       ./.agents/bootstrap.sh changes <name> --solve=<remark> [--by=<who>]
       ./.agents/bootstrap.sh changes <name> --ask
A name can be only its end. For one that begins with -: --change=<name>";
const UNDER: &str = "--under=";
/// Who asked is gone.
static ALONE: AtomicBool = AtomicBool::new(false);

/// The exit code of a command of this crate; None for any other.
pub fn serve(command: &str, args: &[String]) -> Option<u8> {
    if command != "changes" {
        return None;
    }
    let done = match args.split_first().and_then(|(first, rest)| Some((first.strip_prefix(UNDER)?.parse().ok()?, rest))) {
        None => begin(args),
        Some((parent, rest)) => {
            thread::spawn(move || {
                while parent_id() == parent {
                    thread::sleep(Duration::from_millis(50));
                }
                ALONE.store(true, Ordering::Relaxed);
                git::GIT.stop();
                // The other thread can be in a write that nobody reads, and would never end.
                place::leave();
                exit(1);
            });
            answer(rest)
        }
    };
    Some(done.unwrap_or_else(|why| {
        if !ALONE.load(Ordering::Relaxed) {
            eprintln!("changes: {}", visible(why.said(), true));
        }
        1
    }))
}

fn begin(args: &[String]) -> Found<u8> {
    let Some(asked) = asked(args) else { return wrong(USAGE) };
    let mut work = Command::new(std::env::current_exe()?);
    work.arg("changes").arg(format!("{UNDER}{}", id())).args(args.iter().map(|one| path(one))).process_group(0);
    // In a group of its own the other process cannot read from a terminal.
    let text = asked.what.takes().map(remarks::heard).transpose()?.unwrap_or_default();
    let mut child = work.stdin(if text.is_empty() { Stdio::null() } else { Stdio::piped() }).spawn()?;
    if let Some(mut to) = child.stdin.take() {
        let _ = to.write_all(&text); // one that has ended says why
    }
    Ok(child.wait()?.code().map_or(1, |code| code as u8))
}

#[derive(Default, PartialEq)]
enum What {
    #[default]
    Show,
    Diff,
    Say,
    Solve,
    Ask,
    Save,
}

impl What {
    fn takes(&self) -> Option<&'static str> {
        match self {
            Self::Say => Some("a remark"),
            Self::Save => Some("the message of a commit"),
            _ => None,
        }
    }
}

#[derive(Default)]
struct Asked {
    what: What,
    root: Option<String>,
    name: Option<String>,
    file: Option<String>,
    line: Option<String>,
    by: Option<String>,
    remark: Option<String>,
    tree: Option<String>,
    with: Vec<Name>,
}

fn asked(args: &[String]) -> Option<Asked> {
    let mut found = Asked::default();
    let mut args = args.iter();
    while let Some(one) = args.next() {
        let what = match one.split_once('=').map_or(one.as_str(), |(word, _)| word) {
            "--diff" => What::Diff,
            "--say" => What::Say,
            "--ask" => What::Ask,
            "--solve" => What::Solve,
            "--save" => What::Save,
            _ => What::Show,
        };
        if what != What::Show && std::mem::replace(&mut found.what, what) != What::Show {
            return None;
        }
        let (place, said) = match one.split_once('=') {
            _ if one == "--root" => (&mut found.root, args.next()?.as_str()),
            _ if ["--diff", "--say", "--ask"].contains(&one.as_str()) => continue,
            Some(("--change", name)) => (&mut found.name, name),
            Some(("--file", file)) => (&mut found.file, file),
            Some(("--line", line)) => (&mut found.line, line),
            Some(("--by", who)) => (&mut found.by, who),
            Some(("--with", file)) => {
                found.with.push(Name::new(file).ok()?);
                continue;
            }
            Some(("--save", tree)) => (&mut found.tree, tree),
            Some(("--solve", remark)) => (&mut found.remark, remark),
            _ if one.starts_with('-') => return None,
            _ => (&mut found.name, one.as_str()),
        };
        if said.is_empty() || place.replace(said.into()).is_some() {
            return None;
        }
    }
    let whole = match found.what {
        What::Show | What::Ask => found.file.is_none() && found.line.is_none() && found.by.is_none(),
        What::Diff => found.line.is_none() && found.by.is_none(),
        What::Say => found.file.is_some() == found.line.is_some(),
        What::Save => found.tree.is_some() && found.file.is_none() && found.line.is_none() && found.by.is_none(),
        What::Solve => found.remark.is_some() && found.file.is_none() && found.line.is_none(),
    };
    let whole =
        whole && (found.with.is_empty() || [What::Show, What::Diff, What::Save].contains(&found.what) && found.name.is_some());
    (whole && found.root.is_some() && (found.name.is_some() || found.what == What::Show)).then_some(found)
}

/// Where the answer goes. When who asked is gone, Git was stopped and what is known is not true: nothing of it is written, not even
/// what a buffer still has at its end.
struct Out<'a>(StdoutLock<'a>);

impl Write for Out<'_> {
    fn write(&mut self, said: &[u8]) -> io::Result<usize> {
        if ALONE.load(Ordering::Relaxed) { Err(io::Error::other("who asked is gone")) } else { self.0.write(said) }
    }

    fn flush(&mut self) -> io::Result<()> {
        self.0.flush()
    }
}

/// The exit code: 3 when what was shown is another now, or a hook changed what was saved.
fn answer(args: &[String]) -> Found<u8> {
    let Some(asked) = asked(args) else { return wrong(USAGE) };
    let root: PathBuf = path(&asked.root.unwrap_or_default());
    let mut project = Project::new(&root)?;
    let mut out = BufWriter::new(Out(stdout().lock()));
    if asked.what != What::Save {
        project.notes.extend(save::cut(&project));
    }
    let Some(name) = &asked.name else {
        project.notes.extend(remarks::unsaved(&project, project.changes.iter()));
        project.notes.extend(remarks::lost(&project, &root));
        let states = States::new(&project)?;
        let first = First::new(&states.manifest()?);
        let all = together(&project.changes, |change| {
            let look = project.look(change, &[])?;
            let state = states.of(change, look.dirty);
            Ok((look, state))
        });
        let all: Vec<_> = project.changes.iter().zip(all).collect();
        show::list(&project, &all, &first, &mut out)?;
        out.flush()?;
        return Ok(0);
    };
    let change = project.find(name)?;
    let records = Remarks::of(&project, change, &root);
    match asked.what {
        What::Say | What::Solve => {
            let by = remarks::who(&project, &root, asked.by)?;
            if let Some(remark) = &asked.remark {
                records?.solve(remark, &by)?;
                writeln!(out, "Solved: the remark {}.", seen(remark))?;
            } else {
                let text = remarks::received("a remark")?;
                let look = project.look(change, &[])?;
                let line = asked.file.as_deref().zip(asked.line.as_deref());
                let id = records?.say(&project, change, &look, line, &by, &text)?;
                writeln!(out, "Said: the remark {id} of {}.", seen(&change.name))?;
            }
        }
        What::Save => {
            let (text, tree) = (remarks::received("the message of a commit")?, asked.tree.unwrap_or_default());
            let saved = match save::save(&project, change, &root, &tree, &text, &asked.with) {
                Ok(saved) => saved,
                Err(Refused::Changed(why)) => return Ok(another(&why)),
                Err(Refused::No(why)) => return Err(why),
            };
            let (name, files) = (seen(&change.name), show::count(saved.files, "file"));
            writeln!(out, "Saved: {files}, in the commit {} of {name}.", saved.commit)?;
            let left = show::apart(Some(&Ok(saved.seen)), &First::new(&States::new(&project)?.manifest()?), usize::MAX);
            for line in &left {
                writeln!(out, "{line}")?;
            }
            out.flush()?;
            return Ok(saved.another.map_or(0, |why| another(&why)));
        }
        What::Ask => show::ask(&project, change, &records?, &mut out)?,
        What::Show | What::Diff => {
            let states = States::new(&project)?;
            let first = First::new(&states.manifest()?);
            let look = project.look(change, &asked.with)?;
            if let Some(strange) = asked.with.iter().find(|name| !look.unsaved.contains(name)) {
                return wrong(format!("{} is no file that changed and was not saved", seen(strange.as_str())));
            }
            let mut command = show::command(change);
            for word in asked.with.iter().filter_map(|name| shown(&format!("--with={}", name.as_str()))) {
                command += &format!(" {word}");
            }
            let (diff, mut of_main) = (asked.what == What::Diff, None);
            if diff {
                of_main = save::records(&project, change, &asked.with)?;
                show::diff(&project, change, &look, of_main.as_ref(), asked.file.as_deref(), &first, &mut out)?;
            } else {
                show::one(&project, change, &look, &states.of(change, look.dirty), &records, &first, &mut out)?;
                if !(look.files.is_empty() && look.saved.is_empty()) {
                    writeln!(out, "\nTo read what it changes, whole: {command} --diff")?;
                }
            }
            if asked.file.is_none() {
                let next = Next { project: &project, change, look: &look, states: &states, root: &root, command };
                next::say(&next, diff, of_main.as_ref(), &mut out)?;
            }
        }
    }
    if asked.what != What::Diff {
        for note in remarks::unsaved(&project, remarks::places(&project, change, &root)) {
            writeln!(out, "\n{note}.")?;
        }
        if let Some(note) = remarks::lost(&project, &root) {
            writeln!(out, "\n{note}.")?;
        }
    }
    out.flush()?;
    Ok(0)
}

fn another(why: &str) -> u8 {
    if !ALONE.load(Ordering::Relaxed) {
        eprintln!("changes: {}", visible(why, true));
    }
    3
}

/// The work on each one, four at a time, in their order.
fn together<T: Sync, R: Send>(all: &[T], work: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let (next, done) = (AtomicUsize::new(0), Mutex::new(Vec::new()));
    thread::scope(|scope| {
        for _ in 0..all.len().min(4) {
            scope.spawn(|| {
                while let Some((at, one)) = Some(next.fetch_add(1, Ordering::Relaxed)).and_then(|at| Some((at, all.get(at)?))) {
                    let found = work(one);
                    done.lock().unwrap().push((at, found));
                }
            });
        }
    });
    let mut done = done.into_inner().unwrap();
    done.sort_by_key(|(at, _)| *at);
    done.into_iter().map(|(_, found)| found).collect()
}
