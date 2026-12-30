//! The conditions of the manifest on the files of the project: `project_detect[].when` and `applies_when`.
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use base::error::{Found, wrong};
use base::files::MANIFEST;
use base::json::Value;
use base::text::{from_os, path};

struct Entry {
    name: String,
    folder: bool,
    link: bool,
}

pub struct Stack<'a> {
    root: &'a Path,
    /// Only the files that it was given are there.
    given: bool,
    // Each rule looks at the whole project: its folders are read once for all of them.
    seen: RefCell<BTreeMap<PathBuf, Rc<Vec<Entry>>>>,
}

impl<'a> Stack<'a> {
    pub fn new(root: &'a Path) -> Self {
        Self { root, given: false, seen: RefCell::default() }
    }

    /// Of these files and no others: a rule on what Git ignores, or on the packages of others, says nothing of the project.
    pub fn of(root: &'a Path, files: &[String]) -> Self {
        let mut found = BTreeMap::from([(PathBuf::new(), Vec::new())]);
        for file in files {
            let (mut here, mut parts) = (PathBuf::new(), file.split('/').peekable());
            while let Some(name) = parts.next() {
                let (folder, next) = (parts.peek().is_some(), here.join(path(name)));
                let inside: &mut Vec<Entry> = found.entry(here).or_default();
                if !folder || !inside.iter().any(|one| one.folder && one.name == name) {
                    inside.push(Entry { name: name.into(), folder, link: false });
                }
                here = next;
            }
        }
        let seen = found.into_iter().map(|(place, inside)| (place, Rc::new(inside))).collect();
        Self { root, given: true, seen: RefCell::new(seen) }
    }

    /// The rules that this project meets.
    pub fn detected<'m>(&self, rules: &'m [Value]) -> Found<Vec<&'m Value>> {
        let mut found = Vec::new();
        for rule in rules {
            if self.meets(rule.get("when"))? {
                found.push(rule);
            }
        }
        Ok(found)
    }

    /// Whether every condition holds. One with a name that is not known does not.
    pub fn meets(&self, condition: Option<&Value>) -> Found<bool> {
        let Some(condition) = condition.filter(|said| said.is_true()) else { return Ok(true) };
        let Some(items) = condition.dict() else { return wrong(format!("{MANIFEST}: a condition is not an object")) };
        for (kind, patterns) in items.iter().filter(|(_, patterns)| patterns.is_true()) {
            if !matches!(kind.as_str(), "file_exists" | "file_glob") {
                return Ok(false);
            }
            let Some(patterns) = patterns.list() else { return wrong(format!("{MANIFEST}: {kind} is not a list")) };
            let mut found = false;
            for pattern in patterns {
                let parts = parts(pattern)?;
                found = found || if kind == "file_exists" { self.exists(&parts) } else { self.any(Path::new(""), &parts) };
            }
            if !found {
                return Ok(false);
            }
        }
        Ok(true)
    }

    fn exists(&self, parts: &[&str]) -> bool {
        if self.given { self.any(Path::new(""), parts) } else { self.root.join(path(&parts.join("/"))).exists() }
    }

    /// A folder to look in. A link that leaves the project is not one.
    fn folder(&self, here: &Path) -> bool {
        if self.given {
            return self.seen.borrow().contains_key(here);
        }
        let place = self.root.join(here);
        place.is_dir() && place.canonicalize().is_ok_and(|real| real.starts_with(self.root))
    }

    /// One that cannot be read counts as empty, as today: a database or a cache in the project must not stop its renders.
    fn list(&self, here: &Path) -> Rc<Vec<Entry>> {
        if let Some(known) = self.seen.borrow().get(here) {
            return known.clone();
        }
        let entries = fs::read_dir(self.root.join(here)).into_iter().flatten().flatten();
        let found = entries.filter_map(|entry| {
            let kind = entry.file_type().ok()?;
            Some(Entry { name: from_os(&entry.file_name()), folder: kind.is_dir(), link: kind.is_symlink() })
        });
        let found = Rc::new(found.collect::<Vec<_>>());
        self.seen.borrow_mut().insert(here.into(), found.clone());
        found
    }

    /// `glob(..., recursive=True)`: whether it finds anything. `*` and `**` do not see a hidden name. `**` does not go through a
    /// link: what is inside the project it finds in its own place.
    fn any(&self, here: &Path, parts: &[&str]) -> bool {
        let Some((first, rest)) = parts.split_first() else { return !self.given || !self.folder(here) };
        if !self.folder(here) {
            return false;
        }
        if *first == "**" {
            if self.given && rest.is_empty() {
                // Among given files a folder is no answer: only a file in it is.
                return self.any(here, &["**", "*"]);
            }
            return rest.is_empty()
                || self.any(here, rest)
                || self
                    .list(here)
                    .iter()
                    .any(|one| one.folder && !one.name.starts_with('.') && self.any(&here.join(path(&one.name)), parts));
        }
        if !first.contains(['*', '?', '[']) {
            let next = here.join(path(first));
            if self.given {
                return self.list(here).iter().any(|one| one.name == *first) && self.any(&next, rest);
            }
            return if rest.is_empty() { self.root.join(next).symlink_metadata().is_ok() } else { self.any(&next, rest) };
        }
        let pattern = [String::from(*first)];
        self.list(here).iter().any(|one| {
            one.name.starts_with('.') <= first.starts_with('.')
                && checks::inputs::matches(&one.name, &pattern)
                && (rest.is_empty() || one.folder || one.link)
                && self.any(&here.join(path(&one.name)), rest)
        })
    }
}

fn parts(pattern: &Value) -> Found<Vec<&str>> {
    let Some(said) = pattern.text() else { return wrong(format!("{MANIFEST}: a condition has a path that is not a text")) };
    let parts: Vec<&str> = said.split('/').filter(|part| !matches!(*part, "" | ".")).collect();
    if said.starts_with('/') || parts.contains(&"..") {
        return wrong(format!("{MANIFEST}: a condition looks outside the project: {said}"));
    }
    Ok(parts)
}
