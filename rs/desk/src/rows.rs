//! What the page is told of the orders of a repository. An order can change its record: what that says is checked here, and is only
//! text for the page.
use std::collections::{BTreeMap, BTreeSet};
use std::fs::OpenOptions;
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;

use kernel::git_state;
use orders::cli::Cli;
use orders::end::ENDS;
use orders::place::Orders;
use orders::record::{Record, limit, seconds};

use crate::files::{LIST, join, real, word};
use crate::json::Value;
use crate::output::tail;
use crate::records::state;
use crate::text::{from_os, path, readable, visible};
use crate::trouble::Found;
use crate::values::{Said, dict, set, text};

/// Bytes of the end of an answer, and of what a CLI printed.
const ANSWER: u64 = 512 * 1024;
const PRINTED: u64 = 20_000;
/// Characters of a title, and files that are named.
const TITLE: usize = 140;
const FILES: usize = 200;
/// How the page begins an order that corrects another.
const MENDS: [&str; 2] = ["SMFF comprob", "SMFF checked "];
/// Why the spec of an order does not wait for the person. The page has their words.
const WHYS: [&str; 9] = ["ended", "list", "none", "several", "moved", "tools", "check", "team", "error"];
/// A sentence that has one of these says the contrary without it.
const NOT: &str = " no not nothing nobody never avoid without nada nadie nunca evita ni sin ";

/// Without the colours of a terminal.
fn plain(said: &str) -> String {
    let (mut found, mut left) = (String::with_capacity(said.len()), said);
    while let Some((before, after)) = left.split_once("\u{1b}[") {
        found.push_str(before);
        let rest = after.trim_start_matches(|c| ('0'..='?').contains(&c)).trim_start_matches(|c| (' '..='/').contains(&c));
        left = match rest.strip_prefix(|c| ('@'..='~').contains(&c)) {
            Some(rest) => rest,
            None => {
                found.push_str("\u{1b}[");
                after
            }
        };
    }
    (found + left).replace("\r\n", "\n")
}

/// The end of a text of an order as it can be shown.
fn read(folder: &Path, name: &str, most: u64) -> Option<String> {
    let how = (rustix::fs::OFlags::NOFOLLOW | rustix::fs::OFlags::NONBLOCK).bits() as i32;
    let file = OpenOptions::new().read(true).custom_flags(how).open(folder.join(name)).ok()?;
    file.metadata().ok().filter(|info| info.is_file())?;
    Some(readable(&plain(&String::from_utf8_lossy(&tail(&file, most).ok()?.0))))
}

/// What the person wrote, without what SMFF puts around it.
fn asked(folder: &Path, is_new: bool) -> String {
    let said = read(folder, "text", ANSWER).unwrap_or_default();
    let own = said.split_once("\n----- the person says, ").filter(|_| is_new);
    let own = own.and_then(|(_, own)| Some(own.split_once('\n')?.1.rsplit_once("\n----- end, ")?.0.to_string()));
    own.unwrap_or(said)
}

fn short(said: Option<&Value>) -> Value {
    word(said, 200).said()
}

fn list(said: Option<&Value>, one: impl Fn(&Value) -> Option<Value>) -> Value {
    said.and_then(Value::list).map_or(Value::Null, |all| Value::List(all.iter().filter_map(one).take(FILES).collect()))
}

fn name(said: &Value) -> Option<Value> {
    said.text().map(|said| visible(said, false).said())
}

/// None for one that is no order that this version knows.
fn row(orders: &Orders, main: &Path, id: &orders::place::Id, record: &Record) -> Option<Value> {
    let get = |name: &str| record.value().get(name);
    let words = |name: &str| text(record.value(), name);
    let cli = Cli::new(words("cli")?).ok()?;
    let may = words("may").filter(|may| matches!(*may, "read" | "write"))?;
    let is = |name: &str| get(name) == Some(&Value::Bool(true));
    let (is_new, moment) = (is("new"), |name: &str| words(name).and_then(seconds));
    // Who follows an order writes its record again each second: one that says its end, with its turn free, needs no look at the processes.
    let end = ENDS.into_iter().find(|end| words("result") == Some(end) && orders.held(id.as_str()) == Ok(false));
    let looked = || state(orders, id, Ok(record)).unwrap_or(("running", false));
    let (now, is_left) = end.map_or_else(looked, |end| (end, words("why") == Some("left")));
    let minutes = match get("minutes") {
        Some(Value::Int(said)) => limit(*said as f64).ok(),
        Some(Value::Float(said)) => limit(*said).ok(),
        _ => None,
    };
    let minutes = minutes.and_then(|_| get("minutes").cloned());
    let more = if let Some(Value::Int(more @ 1..1_000_000_000)) = get("more") { *more } else { 0 };
    let beyond = get("files").and_then(Value::list).unwrap_or_default().len().saturating_sub(FILES);
    let spec = get("spec").filter(|spec| is_new && spec.dict().is_some_and(|spec| !spec.is_empty())).map(|spec| {
        let why = text(spec, "why").filter(|why| WHYS.contains(why)).unwrap_or("error");
        let said = Some(list(spec.get("said"), name)).filter(|said| *said != Value::Null);
        dict!("why" => (spec.get("ready") != Some(&Value::Bool(true))).then_some(why), "said" => said.unwrap_or(Value::List(Vec::new())))
    });
    let moved = |one: &Value| {
        one.dict()?;
        let folder = visible(text(one, "folder").unwrap_or_default(), false);
        Some(dict!("id" => short(one.get("id")), "status" => short(one.get("status")), "folder" => folder))
    };
    let added = is_new.then(|| list(get("added"), |one| one.text().map(|_| short(Some(one)))));
    let title: String = asked(&orders.folder().join(id.as_str()), is_new).chars().take(3000).collect();
    Some(dict!("id" => id.as_str(), "cli" => cli.as_str(), "may" => may,
        "folder" => real(&from_os(main.join(path(words("folder")?)).as_os_str())), "feature" => short(get("feature")),
        "from" => moment("from"), "to" => moment("to"), "state" => now, "left" => is_left, "panel" => words("why") == Some("panel"),
        "minutes" => minutes, "continues" => short(get("continues")), "session" => short(get("session")), "title" => title, "new" => is_new,
        "files" => list(get("files"), name), "more" => more + beyond as i64, "spec" => spec, "added" => added,
        "answer" => is("answer"), "report" => short(get("report")), "moved" => list(get("moved"), moved)))
}

/// What a text says from where it parts from the one that begins most like it.
fn parted<'a>(texts: impl Iterator<Item = &'a str>) -> BTreeMap<String, String> {
    let all: Vec<&str> = texts.collect::<BTreeSet<_>>().into_iter().collect();
    let common =
        |one: &str, other: &str| one.chars().zip(other.chars()).take_while(|(a, b)| a == b).map(|(a, _)| a.len_utf8()).sum();
    let mut found = BTreeMap::new();
    for (index, one) in all.iter().enumerate() {
        let near = index.checked_sub(1).into_iter().chain([index + 1]).filter_map(|at| all.get(at));
        let at: usize = near.map(|other| common(one, other)).max().unwrap_or(0);
        // Not from the middle of a word, nor without a "no" that its sentence said before.
        let is_word = one[at..].starts_with(char::is_alphanumeric);
        let near =
            |begins: &usize| one[*begins..at].chars().count() <= 24 && !one[*begins..at].contains(['\n', '.', ':', '?', '!']);
        let mut spaces = one[..at].match_indices([' ', '\n']).map(|(space, _)| space + 1);
        let cut = if is_word { spaces.find(near).unwrap_or(at) } else { at };
        // A sentence ends in a line, or in a mark with a space.
        let ends = |(end, mark): (usize, &str)| {
            let next = one[end + 1..cut].chars().next().filter(|next| next.is_whitespace());
            if mark == "\n" { Some(end + 1) } else { next.map(|next| end + 1 + next.len_utf8()) }
        };
        let sentence = one[..cut].rmatch_indices(['.', ':', '?', '!', '\n']).find_map(ends).unwrap_or(0);
        let before = one[sentence..cut].to_lowercase();
        let is_not = before.split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '\'' | '’')).any(|word| {
            let word = word.trim_matches(['\'', '’']);
            !word.is_empty() && NOT.contains(&format!(" {word} ")) || word.ends_with("n't") || word.ends_with("n’t")
        });
        let from = if is_not { sentence } else { cut };
        let said = one[from..].trim_start_matches([' ', '\n', '#', '.', ',', ':', ';', '-']);
        if !said.is_empty() && (at > 30 || one[..at].contains('\n')) {
            let lead = one[..one.len() - said.len()].trim_end_matches([' ', '#', '-']);
            let mark = if lead.is_empty() || lead.ends_with(['.', ':', '?', '!', '\n']) { "" } else { "…" };
            found.insert(one.to_string(), mark.to_string() + said.split('\n').next().unwrap_or_default());
        }
    }
    found
}

/// The orders, the newest first, and how many have a record that is too large.
fn all(orders: &Orders) -> Found<(Vec<Value>, usize)> {
    let main = git_state::repository(orders.common(), Some(orders.common()))?;
    let (mut found, mut skipped) = (Vec::new(), 0);
    for (id, record) in orders.list()?.into_iter().rev() {
        let file = orders.folder().join(id.as_str()).join("order.json");
        if file.symlink_metadata().is_ok_and(|said| said.len() > LIST) {
            skipped += 1;
        } else if let Ok(record) = record {
            let mut one = row(orders, &main, &id, &record);
            // One that ended after its record was read: the rest of its row is of before.
            if record.running()
                && one.as_ref().is_some_and(|one| text(one, "state") != Some("running"))
                && let Ok(now) = orders.record(&id)
            {
                one = row(orders, &main, &id, &now);
            }
            found.extend(one);
        }
    }
    let own = parted(found.iter().filter_map(|one| text(one, "title")));
    let mut titles = BTreeMap::new();
    // From the oldest: the title of what one corrects says more.
    for one in found.iter_mut().rev() {
        let said = text(one, "title").unwrap_or_default();
        let mended = text(one, "continues").filter(|_| MENDS.iter().any(|begin| said.starts_with(begin)));
        let first =
            || said.trim_matches(['#', ' ', '\n']).split('\n').next().unwrap_or_default().trim_matches(['#', ' ']).to_string();
        let title =
            mended.and_then(|before| titles.get(before).cloned()).or_else(|| own.get(said).cloned()).unwrap_or_else(first);
        titles.insert(text(one, "id").unwrap_or_default().to_string(), title.clone());
        let mut short: String = title.chars().take(TITLE).collect();
        if short.len() < title.len() {
            short.push('…');
        }
        set(one, "title", short.said());
    }
    Ok((found, skipped))
}

/// `[orders, why some are not there]`; with an identifier, all that is shown of that one, or null.
pub(crate) fn tell(common: &str, id: &str) -> Found<Value> {
    let Some(orders) = Orders::of(&path(common))? else {
        return Ok(if id.is_empty() { Value::List(vec![Value::List(Vec::new()), Value::Null]) } else { Value::Null });
    };
    let (rows, skipped) = all(&orders)?;
    if id.is_empty() {
        let files = if skipped == 1 { "file" } else { "files" };
        let why = (skipped > 0).then(|| format!("Skipped {skipped} order.json {files} larger than {LIST} bytes"));
        return Ok(Value::List(vec![Value::List(rows), why.said()]));
    }
    let Some(mut one) = rows.into_iter().find(|one| text(one, "id") == Some(id)) else { return Ok(Value::Null) };
    let folder = path(&join(&from_os(orders.folder().as_os_str()), id));
    let is = |name: &str| one.get(name) == Some(&Value::Bool(true));
    let printed = !matches!(text(&one, "state"), Some("running" | "pass"));
    let more = [
        ("text", Some(asked(&folder, is("new")))),
        ("reply", is("answer").then(|| read(&folder, "answer.md", ANSWER)).flatten()),
        ("output", printed.then(|| read(&folder, "output", PRINTED)).flatten()),
    ];
    for (name, said) in more {
        set(&mut one, name, said.said());
    }
    Ok(one)
}

#[cfg(test)]
#[path = "../tests/unit/rows.rs"]
mod tests;
