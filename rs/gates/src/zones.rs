//! Which suites a change needs. `tests/zones.txt` says the zone of each file and the suites of each zone; what it does not say
//! clearly needs every suite.
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

use base::error::{Found, wrong};
use kernel::{candidate, look};

const LIST: &str = "tests/zones.txt";
const LARGEST: u64 = 100_000;
/// Its suites run with any change, and a file of it needs no more.
const ALWAYS: &str = "always";

#[derive(Debug, PartialEq)]
pub enum Need {
    All(String),
    Zones(BTreeSet<String>, BTreeSet<String>),
}

#[derive(Default)]
struct List<'a> {
    files: Vec<(&'a str, &'a str)>,
    suites: BTreeMap<&'a str, Vec<&'a str>>,
}

/// One line that a person and `run-suites.sh` read: `all <why>`, or `suites <names>` after the zones.
pub fn answer(root: &Path, base: &str) -> String {
    match asked(root, base) {
        Ok(Need::Zones(zones, suites)) => {
            let line = |names: BTreeSet<String>| names.into_iter().collect::<Vec<_>>().join(" ");
            format!("zones {}\nsuites {}", line(zones), line(suites))
        }
        Ok(Need::All(why)) => format!("all {}", base::text::quoted(&why)),
        Err(error) => format!("all {}", base::text::quoted(&error.to_string())),
    }
}

fn asked(root: &Path, base: &str) -> Found<Need> {
    let Some(bytes) = look::read(&root.join(LIST), LARGEST)? else { return wrong(format!("there is no {LIST}")) };
    let Ok(text) = String::from_utf8(bytes) else { return wrong(format!("{LIST} is not text")) };
    let mut changed = candidate::changed_paths(root, base, "HEAD")?;
    changed.extend(candidate::candidate_paths_dirty(root)?);
    need(&text, &changed)
}

/// The zones of these files. A file that was moved is here with its two names.
fn need(text: &str, changed: &[String]) -> Found<Need> {
    let list = read(text)?;
    let mut zones = BTreeSet::from([ALWAYS.to_owned()]);
    for name in changed {
        let found: Vec<&str> = list.files.iter().filter(|(_, pattern)| holds(pattern, name)).map(|(zone, _)| *zone).collect();
        if found.is_empty() {
            return Ok(Need::All(format!("{name} is of no zone")));
        }
        zones.extend(found.into_iter().map(str::to_owned));
    }
    let suites = zones.iter().flat_map(|zone| &list.suites[zone.as_str()]).map(|name| (*name).to_owned()).collect();
    Ok(Need::Zones(zones, suites))
}

fn read(text: &str) -> Found<List<'_>> {
    let mut list = List::default();
    for (at, line) in text.lines().enumerate() {
        let mut words = line.split_whitespace();
        let Some(kind) = words.next().filter(|word| !word.starts_with('#')) else { continue };
        let (zone, rest) = (words.next().unwrap_or_default(), words.collect::<Vec<_>>());
        if zone.is_empty() || rest.is_empty() {
            return wrong(format!("{LIST}:{} is not whole", at + 1));
        }
        match kind {
            "files" if rest.iter().all(|one| one.matches('*').count() < 2 && *one != "*") => {
                list.files.extend(rest.into_iter().map(|one| (zone, one)));
            }
            "suites" => list.suites.entry(zone).or_default().extend(rest),
            _ => return wrong(format!("{LIST}:{} is not understood", at + 1)),
        }
    }
    let named: BTreeSet<&str> = list.files.iter().map(|(zone, _)| *zone).collect();
    if !list.suites.contains_key(ALWAYS) || !named.iter().eq(list.suites.keys()) {
        return wrong(format!("{LIST}: each zone needs its files and its suites, and `{ALWAYS}` too"));
    }
    Ok(list)
}

/// A name, a folder that ends in `/`, or one `*` for a part of the last name.
fn holds(pattern: &str, name: &str) -> bool {
    if let Some((start, end)) = pattern.split_once('*') {
        return name.strip_prefix(start).and_then(|rest| rest.strip_suffix(end)).is_some_and(|middle| !middle.contains('/'));
    }
    name == pattern || (pattern.ends_with('/') && name.starts_with(pattern))
}

#[cfg(test)]
#[path = "../tests/unit/zones.rs"]
mod tests;
