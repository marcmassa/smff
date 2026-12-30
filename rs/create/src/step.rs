//! Where a creation is, by its files and not by a note, and what can be done.
use std::path::Path;
use std::thread;

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::{self as of, LIST, MANIFEST, join};
use base::json::{Json, Value};
use base::text::{decoded, path, quoted, readable, shown, unseen, visible};
use flow::creation;
use kernel::git_state::git;
use kernel::inventory;
use kernel::pending::{self, BRIEF, Place};
use orders::place::Orders;

use crate::look::{Seen, look};
use crate::page::{page, rest};
use crate::texts::{self, Kind};
use crate::why::{self, Done, Stop};
use crate::{files, folder, named, say, text};

const FIELDS: [&str; 17] = [
    "root", "why", "step", "left", "faults", "strange", "page", "digest", "hidden", "signed", "old", "order", "change", "own",
    "mend", "commit", "clis",
];
/// Places that are shown of one that was handed over.
const PLACES: usize = 20;

/// What is told of a creation, with every field.
pub struct Said(Vec<(String, Value)>);

impl Said {
    fn new(root: &str) -> Self {
        let mut said = Self(FIELDS.iter().map(|name| (name.to_string(), Value::Null)).collect());
        said.put("root", text(root));
        said
    }

    fn put(&mut self, name: &str, value: Value) {
        if let Some((_, found)) = self.0.iter_mut().find(|(known, _)| known == name) {
            *found = value;
        }
    }

    pub fn get(&self, name: &str) -> &Value {
        self.0.iter().find(|(known, _)| known == name).map_or(&Value::Null, |(_, value)| value)
    }
}

/// What is told of a creation, its record and what it has: all of one look. Of one that was handed over nothing is looked at.
pub struct Told {
    pub said: Said,
    pub record: Value,
    pub seen: Seen,
}

fn command(words: &[&str]) -> String {
    words.iter().map(|word| shown(word).unwrap_or_else(|| quoted(word))).collect::<Vec<_>>().join(" ")
}

fn places(all: &[Place], most: usize) -> Value {
    let list = |one: &Place| {
        Value::List(vec![text(visible(&one.file, false)), Value::Int(one.line as i64), text(visible(&one.what, false))])
    };
    left("places", all.len(), all.iter().take(most).map(list).collect())
}

fn left(what: &str, count: usize, places: Vec<Value>) -> Value {
    Value::Dict(vec![
        ("what".into(), text(what)),
        ("count".into(), Value::Int(count as i64)),
        ("places".into(), Value::List(places)),
    ])
}

pub fn is(record: &Value, name: &str) -> bool {
    record.get(name).is_some_and(Value::is_true)
}

/// The text for the person's own agent.
pub fn own(root: &str, record: &Value) -> String {
    let words = record.get("words").and_then(Value::text).unwrap_or_default();
    format!(
        "Read .agents/INSTALL.md in {root} and finish the installation of SMFF that is begun there: see \"Already installed\". This is \
         what I want to build:\n\n{words}"
    )
}

/// What is left of an installation, by the rule of `brief`.
fn unfinished(root: &str) -> Found<Value> {
    let (place, folders) = (path(root), [root.to_string()]);
    let of_file = |name: &str, error: Trouble| Trouble::Other(format!("{name}: {}", error.why()));
    let manifest = match of::load(&join(root, MANIFEST), &folders) {
        Err(Trouble::Missing(_)) => Value::Null,
        said => said.map_err(|error| of_file(MANIFEST, error))?,
    };
    let has = |name: &str| manifest.get(name).is_some_and(Value::is_true);
    if !has("subagents") {
        return Ok(left("roles", 0, Vec::new()));
    }
    if has("_template_subagents_examples") {
        return Ok(left("examples", 0, Vec::new()));
    }
    // Without it nobody knows whether something is left, and the list below would be empty.
    inventory::load(&place, &place).map_err(|error| of_file(inventory::INVENTORY, error))?;
    of::read_bytes(&join(root, pending::FEATURES), LIST, &folders).map(drop).or_else(|error| match error {
        Trouble::Missing(_) => Ok(()),
        error => Err(of_file(pending::FEATURES, error)),
    })?;
    let all = pending::left(&place, &place, None).map_err(|error| of_file("what is left to write", error))?;
    Ok(if all.is_empty() { Value::Null } else { places(&all, PLACES) })
}

/// One that is over, or that was handed over: that one is never ready.
fn ended(root: &str, record: &Value, said: &mut Said) -> Found<()> {
    let over = is(record, "over");
    if !over {
        match unfinished(root) {
            Ok(left) => said.put("left", left),
            Err(error) => said.put("why", text(error.said())),
        }
        said.put("own", text(own(root, record)));
    }
    let open = *said.get("left") != Value::Null || *said.get("why") != Value::Null;
    said.put(
        "step",
        text(if over {
            "done"
        } else if open {
            "own"
        } else {
            "ended"
        }),
    );
    if (over || !open) && !git(&path(root), &["rev-parse", "--verify", "-q", "HEAD"], Some(b""))?.well() {
        let (add, commit) = (["git", "-C", root, "add", "-A"], ["git", "-C", root, "commit", "-m", "Start of the project"]);
        said.put("commit", text(format!("{} && {}", command(&add), command(&commit))));
    }
    Ok(())
}

/// Refused when an order that nobody ended can have changed the record. `all`: also when one works in another copy.
pub fn settled(root: &str, all: bool) -> Found<()> {
    let common = path(root).join(".git");
    for (order, kept) in creation::kept(&common)? {
        let works = Orders::of(&common)?.map_or(Ok(false), |orders| orders.held(&order))?;
        if works && all {
            return wrong(format!("{order} works in another copy: wait for its end"));
        }
        // It can have ended between the two.
        if !works && kernel::look::entry(&kept)?.is_some() {
            let back = command(&["mv", &named(&kept), &named(&common.join(creation::RECORD))]);
            return wrong(format!(
                "nobody ended {order}, which can have changed what this creation has. End it: ./.agents/bootstrap.sh order \
                 --stop={order} --folder={}. If this is said again after that, put back what there was: {back}",
                command(&[root])
            ));
        }
    }
    Ok(())
}

/// `root` is without links.
pub fn told(smff: &Path, root: &str) -> Found<Told> {
    let record = files::load(root)?;
    settled(root, false)?;
    let mut said = Said::new(root);
    for name in ["faults", "strange"] {
        said.put(name, Value::List(Vec::new()));
    }
    for name in ["signed", "old"] {
        said.put(name, Value::Bool(false));
    }
    said.put("hidden", Value::Int(0));
    if is(&record, "over") || is(&record, "own") {
        ended(root, &record, &mut said)?;
        return Ok(Told { said, record, seen: Seen::new() });
    }
    let (seen, odd) = look(root, &record);
    let data = files::get(root, BRIEF).unwrap_or_default().0;
    let (words, digest) = (decoded(&data), sha256(&data));
    let (sign, mut left) = page(&words, &record);
    let (mut step, mut faults) = (if left.is_empty() { "agree" } else { "brief" }, Vec::new());
    // What was looked at has to be what is read now.
    if record.get("agreed").and_then(Value::text) == Some(&digest) && seen.get(BRIEF) == Some(&Some(digest.clone())) {
        (left, faults) = rest(root, &seen, &record);
        step = if left.is_empty() && faults.is_empty() { "finish" } else { "rest" };
    }
    let written = record.get("written").and_then(Value::dict).unwrap_or_default();
    let as_written = |(name, mark): &(String, Value)| seen.get(name).is_some_and(|now| now.as_deref() == mark.text());
    let old = !written.is_empty() && written.iter().all(as_written);
    said.put("step", text(step));
    said.put("page", text(readable(&words)));
    said.put("digest", text(digest));
    said.put("hidden", Value::Int(unseen(&words) as i64));
    said.put("signed", Value::Bool(step == "agree" && sign.is_none()));
    said.put("old", Value::Bool(old));
    said.put("own", text(own(root, &record)));
    said.put("clis", record.get("clis").cloned().unwrap_or(Value::Null));
    if !left.is_empty() {
        said.put("left", places(&left, usize::MAX));
    }
    said.put("faults", Value::List(faults.iter().map(|(of, word)| Value::List(vec![text(of), text(*word)])).collect()));
    let strange = odd
        .iter()
        .map(|one| Value::Dict(vec![("what".into(), text(one.what)), ("path".into(), text(visible(&one.path, false)))]));
    said.put("strange", Value::List(strange.collect()));
    if odd.iter().any(|one| matches!(one.what, "changed" | "gone")) {
        let bootstrap = named(&smff.join(".agents/bootstrap.sh"));
        said.put("mend", text(command(&["bash", &bootstrap, "create", &format!("--mend={root}")])));
    }
    if record.get("will").is_some() {
        // The settings of an agent program can be there, with their hooks.
        if step != "finish" {
            said.put("why", text(format!("begins: {}", why::of("begins"))));
        }
    } else if odd.is_empty() {
        // No order begins with something that nobody expects.
        let wants = record.get("words").and_then(Value::text).unwrap_or_default();
        if step != "finish" || old {
            let kind = if matches!(step, "brief" | "agree") { Kind::Brief } else { Kind::Rest };
            said.put("order", text(texts::order(smff, kind, wants, &faults)?));
        }
        if step != "brief" {
            said.put("change", text(texts::order(smff, Kind::Change, "", &[])?));
        }
    }
    Ok(Told { said, record, seen })
}

/// A line for each folder: one that fails says why, and the others go on. A disk that does not answer holds no other line.
pub fn steps(smff: &Path, folders: &[String]) -> Found<()> {
    let tell = |root: &String| {
        let said = match told(smff, root) {
            Ok(told) => told.said,
            Err(error) => {
                let mut said = Said::new(root);
                said.put("why", text(visible(error.said(), false)));
                // A record that cannot be looked at may be of a creation.
                let never = path(root)
                    .join(files::RECORD)
                    .symlink_metadata()
                    .is_err_and(|error| matches!(error.kind(), std::io::ErrorKind::NotFound | std::io::ErrorKind::NotADirectory));
                if never {
                    said.0.push(("never".into(), Value::Bool(true)));
                }
                said
            }
        };
        say(&(Value::Dict(said.0).to_json() + "\n"))
    };
    thread::scope(|scope| {
        let asked: Vec<_> = folders.iter().map(|root| scope.spawn(move || tell(root))).collect();
        asked.into_iter().try_for_each(|one| one.join().unwrap_or_else(|_| wrong("a folder could not be told")))
    })
}

/// The text of the next order, as it is. Without one, why.
pub fn order(smff: &Path, root: &str) -> Done<String> {
    folder(root)?;
    let Told { said, record, .. } = told(smff, root)?;
    if let Value::Text(order) = said.get("order") {
        return Ok(order.clone());
    }
    Err(Stop::Refused(if is(&record, "over") {
        "over"
    } else if is(&record, "own") {
        "own"
    } else if said.get("strange").is_true() {
        "strange"
    } else if record.get("will").is_some() {
        "begins"
    } else {
        "step"
    }))
}
