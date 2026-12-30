//! The role cards and steering files that a render makes when they are missing, and the roles of SMFF that are in no list.
use std::collections::BTreeSet;

use base::digest::sha256;
use base::error::Found;
use base::files::is_file;
use base::json::Value;
use base::text::{lines, utf8};
use kernel::python::str_of;
use kernel::safe_fs::{self, Kind, Name};

use crate::project::{Project, list, needed};
use crate::stack::Stack;
use crate::{disk, say};

/// The roles that SMFF installs. Any other folder there is of the project.
const OURS: [&str; 5] = ["architect-qa", "harness", "implementer", "reviewer", "spec-author"];

pub fn applies(stack: &Stack, role: &Value) -> Found<bool> {
    let when = role.get("applies_when").filter(|when| **when != Value::Null);
    Ok(when.is_some() && stack.meets(when)? || role.get("default").is_some_and(Value::is_true))
}

/// A line that is only `[Area 1]` is for who reads the template, and not for the role.
fn placeholder(line: &str) -> Option<&str> {
    let start = line.trim_start();
    let word = start.trim_end().strip_prefix('[')?.strip_suffix(']')?;
    let plain = |c: char| c.is_ascii_alphanumeric() || matches!(c, ' ' | '_' | '-');
    (word.len() <= 31 && word.starts_with(|c: char| c.is_ascii_alphabetic()) && word.chars().all(plain))
        .then(|| &line[..line.len() - start.len()])
}

/// The card of a role that has none, from `agent-template`. None: it has one. Some(None): there is no template.
pub fn card(project: &Project, role: &Value) -> Found<Option<Option<String>>> {
    let file = needed(role, "role_file", "the role")?;
    Name::new(file).map_err(|_| base::error::Trouble::Other(format!("{file} is not a path of the project")))?;
    if project.root.join(base::text::path(file)).exists() {
        return Ok(None);
    }
    let Some(template) = project.text(".agents/subagents/agent-template/SUBAGENT.md")? else { return Ok(Some(None)) };
    let description = role.get("description").filter(|said| said.is_true()).map(str_of);
    let (mut name, mut description) = (Some(needed(role, "name", "a role")?), description);
    let (mut code, mut found) = (false, String::new());
    for line in lines(&template) {
        code ^= line.trim_start().starts_with("```");
        let value = |key: &str| line.strip_prefix(key).map(str::trim);
        if !code && let Some(indent) = placeholder(line) {
            found.push_str(&format!("{indent}<!-- TODO: write this section -->"));
        } else if value("name:") == Some("agent-template")
            && let Some(name) = name.take()
        {
            found.push_str(&format!("name: {name}"));
        } else if value("description:").is_some_and(|said| said.len() > 1 && said.starts_with('"') && said.ends_with('"'))
            && let Some(said) = description.take()
        {
            found.push_str(&format!("description: \"{said}\""));
        } else {
            found.push_str(line);
        }
        found.push('\n');
    }
    Ok(Some(Some(found)))
}

/// Write a file that is not there. One that is, whatever it is, stays.
pub fn create(project: &Project, name: &str, content: &str) -> Found<bool> {
    if kernel::look::entry(&project.root.join(base::text::path(name)))?.is_some() {
        return Ok(false);
    }
    let Some(content) = utf8(content) else { return base::error::wrong(format!("{name} would have half a character")) };
    disk::publish(&project.root, name, content.as_bytes())?;
    Ok(true)
}

/// S10: a project without a brief, and with no steering of its own, gets the examples of its manifest: those that are not there, each
/// with its text.
pub fn lacks_steering(project: &Project) -> Found<Vec<(String, String)>> {
    let manifest = &project.manifest;
    if !list(manifest, "steering")?.is_empty() || is_file(&base::files::join(&project.place, kernel::pending::BRIEF))? {
        return Ok(Vec::new());
    }
    let roles: Vec<&Value> = list(manifest, "subagents")?.iter().filter_map(|role| role.get("name")).collect();
    let mut made = Vec::new();
    for example in list(manifest, "_template_steering_examples")? {
        let everyone = [Value::Text("*".into())];
        let to = if example.get("applies_to").is_some() { list(example, "applies_to")? } else { &everyone };
        if !to.iter().any(|role| role.text() == Some("*") || roles.contains(&role)) {
            continue;
        }
        let file = needed(example, "file", "an example of steering")?;
        let file = format!("steering/{}", file.rsplit('/').next().unwrap_or(file));
        let (name, description) = (example.get("name").map(str_of), example.get("description").map(str_of));
        let (name, description) = (name.unwrap_or_default(), description.unwrap_or_default());
        let to: BTreeSet<String> = to.iter().map(str_of).collect();
        let to = to.into_iter().collect::<Vec<_>>().join("\n  - ");
        let content = format!(
            "---\nname: {name}\ndescription: \"{description}\"\napplies_to:\n  - {to}\n---\n\n# {name}\n\n\
             <!-- TODO: customize this steering file for the project -->\n"
        );
        if kernel::look::entry(&project.root.join(base::text::path(&file)))?.is_none() {
            made.push((file, content));
        }
    }
    Ok(made)
}

pub fn steering(project: &Project) -> Found<Vec<String>> {
    let mut made = Vec::new();
    for (file, content) in lacks_steering(project)? {
        if create(project, &file, &content)? {
            made.push(file);
        }
    }
    Ok(made)
}

/// The roles of SMFF with a card here, and in no list of the manifest.
pub fn orphans(project: &Project) -> Found<Vec<&'static str>> {
    let mut listed = Vec::new();
    for part in ["subagents", "_template_subagents_examples"] {
        listed.extend(list(&project.manifest, part)?.iter().filter_map(|role| role.get("name")?.text()));
    }
    let card = |name: &str| is_file(&format!("{}/.agents/subagents/{name}/SUBAGENT.md", project.place));
    let mut found = Vec::new();
    for name in OURS {
        if !listed.contains(&name) && card(name)? {
            found.push(name);
        }
    }
    Ok(found)
}

pub type Pruned = (Vec<&'static str>, Vec<String>);
pub type Leaving = (&'static str, Vec<Name>, bool);

pub fn say_pruned((pruned, kept): &Pruned) {
    if !pruned.is_empty() {
        say(&format!("Deleted, for they are roles of SMFF in no list of the manifest: {}", pruned.join(", ")));
    }
    if !kept.is_empty() {
        say(&format!("Left there, because they are not SMFF's or somebody changed them: {}", kept.join(", ")));
    }
}

/// S6: of those roles, only what the inventory has with the same digest goes. Gives each role with what goes of it and whether that is
/// all, and the files that stay.
pub fn leaving(project: &Project) -> Found<(Vec<Leaving>, Vec<String>)> {
    let (mut leaving, mut kept) = (Vec::new(), Vec::new());
    let installed = project.inventory.as_ref().and_then(|data| data.get("files"));
    for name in orphans(project)? {
        let folder = format!(".agents/subagents/{name}");
        // A link, or a folder below one: it is not looked at.
        let Ok(files) = safe_fs::list(&project.root, &Name::new(&folder)?) else {
            kept.push(folder);
            continue;
        };
        let before = kept.len();
        let mut ours = Vec::new();
        for (file, kind) in &files {
            let path = format!("{folder}/{file}");
            let digest = installed.and_then(|files| files.get(&path)?.get("sha256")?.text());
            let place = Name::new(&path)?;
            let same = *kind == Kind::File
                && digest.is_some()
                && safe_fs::read(&project.root, &place, None)?.is_some_and(|data| digest == Some(&sha256(&data)));
            if same { ours.push(place) } else { kept.push(path) }
        }
        if !ours.is_empty() {
            leaving.push((name, ours, kept.len() == before));
        }
    }
    Ok((leaving, kept))
}

/// Gives the roles with something deleted, and the files that stay.
pub fn prune(project: &Project) -> Found<Pruned> {
    let (leaving, kept) = leaving(project)?;
    let mut pruned = Vec::new();
    for (name, files, all) in leaving {
        files.iter().try_for_each(|place| safe_fs::remove(&project.root, place))?;
        if let Some(last) = files.last().filter(|_| all) {
            safe_fs::remove_empty_parents(&project.root, last)?;
        }
        pruned.push(name);
    }
    Ok((pruned, kept))
}
