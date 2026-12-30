//! What a project has that nobody expects: a file of SMFF that changed or is gone, a new one that a program or an agent would run or
//! obey, and what Git would run.
use std::collections::BTreeMap;

use ::look::git;
use base::chars::is_printable;
use base::json::Value;
use base::text::{cut, visible};
use kernel::pending::{BRIEF, FEATURES};
use rustix::fs::FileType;

use crate::files;

/// What the second order writes.
pub const REST: [&str; 4] = ["README.md", "DESIGN.md", "steering/global-conventions.md", FEATURES];
/// `AGENTS.md` tells every agent to write them.
pub const NOTED: [&str; 2] = ["progress/current.md", "progress/history.md"];
/// It is taken away when nobody wrote it.
pub const GOES: &str = "steering/implementer-patterns.md";
const PLAIN: &str = ".md .txt .csv .pdf .png .jpg .jpeg .gif .webp .heic .tif .tiff .bmp .svg .doc .docx .xls .xlsx .ppt .pptx .odt \
                     .ods .odp .rtf .pages .numbers .key";
/// An agent program reads by itself a `.md` whose name begins so.
const AGENTS: [&str; 3] = ["claude", "gemini", "agents"];
/// Characters of a setting that are shown.
const LONG: usize = 500;

/// Each name with its mark. One that is not known here has none.
pub type Seen = BTreeMap<String, Option<String>>;

pub struct Odd {
    /// `changed`, `gone`, `new` or `git`.
    pub what: &'static str,
    pub path: String,
}

/// A name as a disk may understand it: without capitals, nor what is not seen, and with the accents apart where that can end one of
/// the words that are looked for.
fn folded(name: &str) -> String {
    let mut found = String::with_capacity(name.len());
    for one in name.chars().filter(|one| is_printable(*one)).flat_map(char::to_lowercase) {
        match one {
            'ſ' => found.push('s'),
            _ if "èéêëēĕėęěȅȇȩḕḗḙḛḝẹẻẽếềểễệ".contains(one) => found.push_str("e\u{301}"),
            _ if "ìíîïĩīĭįǐȉȋḭḯỉị".contains(one) => found.push_str("i\u{301}"),
            _ if "śŝşšșṡṣṥṧṩ".contains(one) => found.push_str("s\u{301}"),
            _ => found.push(one),
        }
    }
    found
}

/// Whether nothing runs a file nor reads it by itself, by its name.
fn plain(name: &str) -> bool {
    let name = folded(name);
    let mut parts: Vec<&str> = name.split('/').collect();
    let last = parts.pop().unwrap_or_default();
    PLAIN.split(' ').any(|end| last.ends_with(end))
        && parts.first() != Some(&"hooks")
        && !parts.iter().any(|part| part.starts_with('.'))
        && !(last.ends_with(".md") && AGENTS.iter().any(|agent| last.starts_with(agent)))
}

/// A setting without the user and password of a URL. What could be a command stays.
fn open(value: &str) -> String {
    let (mut found, mut rest) = (String::new(), value);
    while let Some((before, after)) = rest.split_once("://") {
        let ends = |one: char| one.is_whitespace() || "\"'\\;|&$`()<>{},".contains(one);
        let (word, more) = after.split_at(after.find(ends).unwrap_or(after.len()));
        found.push_str(before);
        found.push_str("://");
        // A word can have another address inside.
        match word.rsplit_once('@') {
            Some((_, host)) => found.extend(["[redacted]@", host]),
            None => found.push_str(word),
        }
        rest = more;
    }
    let found = visible(&(found + rest), false);
    let short = cut(&found, LONG);
    if short.len() == found.len() { found } else { format!("{short} [...]") }
}

/// All that a project has, and what of it cannot be there.
pub fn look(root: &str, record: &Value) -> (Seen, Vec<Odd>) {
    let of = |group: &str, name: &str| record.get(group).and_then(|all| all.get(name));
    let signed = record.get("lines").is_some();
    let (mut seen, mut odd) = (Seen::new(), Vec::new());
    for (name, mode) in files::walk(root) {
        let is_file = FileType::from_raw_mode(mode as _) == FileType::RegularFile;
        if is_file && name.rsplit('/').next() == Some(".DS_Store") {
            continue;
        }
        let ours = of("files", &name);
        let is_plain = ours.is_none() && plain(&name);
        // Only a text is looked at by the checks, so no other new file is read: it can be large.
        let wanted = is_file && (!is_plain || of("will", &name).is_some() || name.ends_with(".md"));
        let known = if wanted { files::get(root, &name).map(|found| files::mark(&found)) } else { None };
        let expected = known
            .as_deref()
            .is_some_and(|mark| [ours, of("will", &name)].into_iter().flatten().any(|wanted| wanted.text() == Some(mark)));
        let late = REST.contains(&name.as_str());
        let document = known.is_some() && (name == BRIEF || NOTED.contains(&name.as_str()) || late && signed);
        if !expected && !(is_file && mode & 0o111 == 0 && (is_plain || document)) {
            odd.push(Odd { what: if ours.is_some() { "changed" } else { "new" }, path: name.clone() });
        }
        seen.insert(name, known);
    }
    for (name, _) in record.get("files").and_then(Value::dict).unwrap_or_default() {
        if !seen.contains_key(name) && name != GOES && of("will", name) != Some(&Value::Null) {
            odd.push(Odd { what: "gone", path: name.clone() });
        }
    }
    let before = record.get("git").and_then(Value::list).unwrap_or_default();
    for (name, value) in git::runs(root) {
        let is = |pair: &Value| matches!(pair.list(), Some([a, b]) if a.text() == Some(&name) && b.text() == Some(&value));
        if !before.iter().any(is) {
            odd.push(Odd {
                what: "git",
                path: if name.starts_with("hooks/") { name } else { format!("{name} = {}", open(&value)) },
            });
        }
    }
    (seen, odd)
}

#[cfg(test)]
#[path = "../tests/unit/look.rs"]
mod tests;
