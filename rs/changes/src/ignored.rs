//! What Git was told to leave out of a folder, and who told it.
use std::path::Path;

use base::error::Found;
use base::text::path;
use kernel::safe_fs::Name;

use crate::aside::Aside;
use crate::git::{Git, IGNORED, answers, parts};
use crate::tree::within;

/// Whose rule it is.
#[derive(Clone, Debug, PartialEq)]
pub enum Rule {
    /// A `.gitignore` of the folder. It is said there whether the last commit has it so.
    File(Name),
    /// Only in the Git folder or its settings, where nobody sees it.
    Repository(String),
    /// The settings of this user, for all of their projects.
    Person,
}

/// The files that are left out, a folder as one, with `/` at its end taken away.
pub fn ignored(aside: &Aside, git: &Git, folder: &Path) -> Found<Vec<(Name, Rule)>> {
    let said = git.ask(&IGNORED)?;
    // Without a folder before it, `:` at the beginning of a name has a meaning.
    let names: Vec<String> = parts(&said).map(|name| format!("./{name}")).collect();
    if names.is_empty() {
        return Ok(Vec::new());
    }
    let scope = git.end(&["config", "--show-scope", "-z", "--get", "core.excludesFile"], None)?.found()?.unwrap_or_default();
    let of_repository = matches!(parts(&scope).next().as_deref(), Some("local" | "worktree"));
    let exclude = aside.shared_folder().join("info/exclude").canonicalize().ok();
    let said = aside.tell(git, &["check-ignore", "-z", "-v", "-n", "--stdin"], names.iter().map(String::as_str), 0)?;
    let mut found = Vec::new();
    for [source, _, pattern, name] in answers(&said, names.len())? {
        let name = name.trim_start_matches("./");
        let whole = name.strip_suffix('/');
        let file = path(&source);
        let rule = if source.is_empty() || pattern.starts_with('!') {
            if whole.is_some() {
                continue; // no rule is of this folder, and each file in it is in the list
            }
            Rule::Repository("an unknown rule".into())
        } else if file.is_relative()
            && let Some(over) = source.strip_suffix(".gitignore")
            && (over.is_empty() || over.ends_with('/') && within(name, over.trim_end_matches('/')))
        {
            Rule::File(Name::new(&source)?)
        } else if of_repository || exclude.is_some() && folder.join(&file).canonicalize().ok() == exclude {
            Rule::Repository(source)
        } else {
            Rule::Person
        };
        found.push((Name::new(whole.unwrap_or(name))?, rule));
    }
    Ok(found)
}
