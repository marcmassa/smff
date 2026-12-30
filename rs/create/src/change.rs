//! What a person decides of a creation: to agree to its page, to go on with their own agent, and to have the files of SMFF back.
use std::fs::DirBuilder;
use std::os::unix::fs::DirBuilderExt;
use std::path::Path;
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::process::Commands;
use base::text::{path, unseen};
use kernel::pending::BRIEF;
use kernel::safe_fs::{Name, folder_of};
use orders::place::Orders;
use orders::record::May;
use orders::turn::Turn;
use rustix::fs::renameat;
use rustix::io::Errno;
use update::signals::Signals;

use crate::look::{REST, look};
use crate::make::MODULES;
use crate::step::{self, Told, is, told};
use crate::why::{Done, Stop};
use crate::{files, page, text};

/// Where the files of SMFF are made again.
const AGAIN: &str = ".git/smff/again";
/// Characters of a signature.
const LONGEST: usize = 200;

pub fn set(record: &mut Value, name: &str, value: Value) {
    let Value::Dict(items) = record else { return };
    match items.iter_mut().find(|(known, _)| known == name) {
        Some((_, found)) => *found = value,
        None => items.push((name.into(), value)),
    }
}

/// Works with the turn of the orders of the folder: no agent writes meanwhile, nor another of these commands. `but`: what it can have
/// been already, `own` or `over`.
pub fn alone<T>(smff: &Path, root: &str, but: Option<&str>, work: impl FnOnce(Told, &Turn, &Signals) -> Done<T>) -> Done<T> {
    let signals = Signals::listen()?;
    files::load(root)?; // before anything is made there
    let turn = Orders::make(&path(root).join(".git"))?.lock(&path(root), "create", May::Write, &[])?;
    let done = step::settled(root, true).and_then(|()| told(smff, root)).map_err(Stop::from).and_then(|told| {
        match ["own", "over"].into_iter().find(|one| is(&told.record, one) && but != Some(one)) {
            Some(word) => Err(Stop::Refused(word)),
            None => work(told, &turn, &signals),
        }
    });
    let freed = turn.free();
    let done = done?;
    freed?;
    Ok(done)
}

/// The name of who agrees, as it is written in the page.
fn signature(by: &str) -> Done<String> {
    let by = by.split(' ').filter(|part| !part.is_empty()).collect::<Vec<_>>().join(" ");
    let good = by.starts_with(char::is_alphanumeric)
        && by.chars().count() <= LONGEST
        && unseen(&by) == 0
        && !by.contains(|one: char| one.is_control() || matches!(one, '<' | '>' | '\u{2028}' | '\u{2029}'));
    if good { Ok(by) } else { Err(Stop::Refused("by")) }
}

/// The day where the person is.
fn today() -> Found<String> {
    let mut asked = Command::new("date");
    asked.arg("+%Y-%m-%d").current_dir("/");
    let (well, said, _) = Commands::new(1).execute(asked, "date", 5)?;
    let said = String::from_utf8_lossy(&said).trim().to_string();
    let form = said.len() == 10 && said.bytes().all(|byte| byte.is_ascii_digit() || byte == b'-');
    if well && form { Ok(said) } else { wrong("the date is not known") }
}

/// Signs the page that was seen, by its digest. The record goes first: a cut leaves a page that can be agreed to again.
pub fn agree(smff: &Path, root: &str, digest: &str, by: &str) -> Done<()> {
    if std::env::var_os(orders::MARK).is_some() {
        return Err(Stop::Refused("order"));
    }
    let by = signature(by)?;
    alone(smff, root, None, |Told { said, mut record, seen }, _, signals| {
        if said.get("strange").is_true() {
            return Err(Stop::Refused("strange"));
        }
        if said.get("signed").is_true() {
            return Err(Stop::Refused("signed"));
        }
        if said.get("step").text() != Some("agree") {
            return Err(Stop::Refused("step"));
        }
        // It is read again: what is written is made from the bytes that have that digest.
        let (page, mode) = files::get(root, BRIEF).ok_or(Stop::Refused("changed"))?;
        if sha256(&page) != digest {
            return Err(Stop::Refused("changed"));
        }
        let page = String::from_utf8(page).map_err(|_| Stop::Refused("step"))?;
        let at = page::page(&page, &record).0.ok_or(Stop::Refused("signed"))?;
        let line = format!("{by} · {}", today()?);
        let mut lines: Vec<&str> = page.split('\n').collect();
        let signed = if lines[at].ends_with('\r') { format!("{line}\r") } else { line.clone() };
        lines[at] = &signed;
        let page = lines.join("\n").into_bytes();
        let before = record.get("lines").and_then(Value::list).map(<[Value]>::to_vec);
        // What was written for the page of before is told as old, if all of it was.
        let (left, faults) = page::rest(root, &seen, &record);
        let mut written = Vec::new();
        if before.is_some() && left.is_empty() && faults.is_empty() {
            written.extend(REST.iter().filter_map(|name| Some((name.to_string(), text(seen.get(*name)?.as_deref()?)))));
        }
        let mut all = before.unwrap_or_default();
        all.push(text(line));
        set(&mut record, "lines", Value::List(all));
        set(&mut record, "agreed", text(sha256(&page)));
        set(&mut record, "written", Value::Dict(written));
        signals.proceed()?;
        files::save(root, &record)?;
        files::put(root, BRIEF, &(page, mode))?;
        Ok(())
    })
}

/// Hands it over, for good. Gives the text for the person's own agent.
pub fn own(smff: &Path, root: &str) -> Done<String> {
    alone(smff, root, Some("own"), |Told { mut record, .. }, _, _| {
        set(&mut record, "own", Value::Bool(true));
        files::save(root, &record)?;
        Ok(step::own(root, &record))
    })
}

/// The folder where SMFF makes its files again, which ends with this value.
pub struct Again(String);

impl Again {
    /// Refused when they are not those with which this project was begun: an agent can write the record, and not this.
    pub fn new(smff: &Path, root: &str, record: &Value) -> Done<Self> {
        let again = Self(format!("{root}/{AGAIN}"));
        again.remove()?;
        let place = path(&again.0);
        DirBuilder::new().mode(0o700).create(&place).map_err(|error| kernel::python::os_error(&error, &place))?;
        update::export_to(smff, &again.files(), MODULES)?;
        let made = files::marks(&again.files());
        let begun = record.get("files").and_then(Value::dict).unwrap_or_default();
        let same = begun.len() == made.len()
            && begun
                .iter()
                .all(|(name, mark)| made.get(name).is_some_and(|made| made.is_some() && made.as_deref() == mark.text()));
        if same { Ok(again) } else { Err(Stop::Refused("version")) }
    }

    fn files(&self) -> String {
        format!("{}/x", self.0)
    }

    fn remove(&self) -> Found<()> {
        remove(&self.0)
    }
}

impl Drop for Again {
    fn drop(&mut self) {
        let _ = self.remove(); // the next one takes it away before it begins
    }
}

/// Deletes a folder of work, or the link that is in its place.
pub fn remove(place: &str) -> Found<()> {
    let place = path(place);
    let Some(found) = kernel::look::entry(&place)? else { return Ok(()) };
    let done = if found.is_dir() { std::fs::remove_dir_all(&place) } else { std::fs::remove_file(&place) };
    done.map_err(|error| kernel::python::os_error(&error, &place))
}

/// Puts back the files of SMFF that changed or are gone, and gives their names. What was in their place is kept in the Git folder.
pub fn mend(smff: &Path, root: &str) -> Done<Vec<String>> {
    alone(smff, root, None, |Told { record, seen, .. }, _, signals| {
        let again = Again::new(smff, root, &record)?;
        let wrong = || {
            let odd = look(root, &record).1.into_iter();
            let mut names: Vec<_> = odd.filter(|one| matches!(one.what, "changed" | "gone")).map(|one| one.path).collect();
            names.sort();
            names
        };
        let mended = wrong();
        for name in mended.iter().filter(|name| !seen.contains_key(*name)) {
            files::named(root, name)?;
        }
        let at = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |at| at.as_nanos());
        for name in wrong() {
            signals.proceed()?;
            let Some(made) = files::get(&again.files(), &name) else { return Err(Stop::Refused("version")) };
            aside(root, &name, &format!(".git/smff/mended/{at}/{name}"))?;
            files::put(root, &name, &made)?;
        }
        Ok(mended)
    })
}

/// Moves what is in the place of a file, whatever it is.
fn aside(root: &str, name: &str, to: &str) -> Found<()> {
    let (from, old) = match folder_of(&path(root), &Name::new(name)?, false) {
        Err(Trouble::Missing(_)) => return Ok(()),
        found => found?,
    };
    if kernel::look::entry(&path(root).join(path(name)))?.is_none() {
        return Ok(());
    }
    let (folder, new) = folder_of(&path(root), &Name::new(to)?, true)?;
    match renameat(&from, &old, &folder, &new) {
        Ok(()) | Err(Errno::NOENT) => Ok(()),
        Err(error) => wrong(format!("{name} cannot be moved to {to}: {}", base::error::words(&error.into()))),
    }
}
