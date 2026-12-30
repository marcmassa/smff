//! The roles that `init --apply` makes from the examples of the manifest, and the card of each one. Nothing here writes.
use base::error::{Found, wrong};
use base::json::Value;
use base::text::{lines, strip};
use kernel::python::str_of;

use crate::project::{Project, list, needed, put, text};
use crate::{scaffold, warn};

/// Always made: who plans and reviews, and who builds. The other examples come only when they are asked for.
pub const DEFAULT: [&str; 2] = ["architect-qa", "implementer"];
/// What only an example has.
pub const OF_EXAMPLES: [&str; 3] = ["_lifecycle", "_intent", "category"];
const TEMPLATE: &str = ".agents/subagents/agent-template";

pub struct Role {
    pub entry: Value,
    /// What it can edit; None for an example as it is.
    globs: Option<Vec<String>>,
}

pub struct Card {
    pub name: String,
    pub content: String,
    /// From `agent-template`: somebody has to write it.
    pub unwritten: bool,
}

fn plain(name: &str) -> bool {
    name.len() <= 40
        && name.starts_with(|c: char| c.is_ascii_lowercase())
        && name.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

/// `python=**/*.py,tests/**`: the name of the role, and what it can edit.
pub fn implementer(said: &str) -> Found<(String, Vec<String>)> {
    let (label, globs) = said.split_once('=').unwrap_or((said, ""));
    let globs: Vec<String> = globs.split(',').map(strip).filter(|glob| !glob.is_empty()).map(String::from).collect();
    let label = strip(label);
    if globs.is_empty() || !plain(label) {
        return wrong(format!(
            "--implementer '{said}' is not <language>=<glob>[,<glob>...] (for example python=**/*.py), with a language in \
             lowercase letters, digits and '-'"
        ));
    }
    Ok((if label.ends_with("implementer") { label.into() } else { format!("{label}-implementer") }, globs))
}

fn folder(name: &str) -> String {
    format!(".agents/subagents/{name}")
}

/// An example as a role of the project. It says its rule for the approved spec before any wildcard.
pub fn from_example(example: &Value) -> Found<Role> {
    let name = needed(example, "name", "an example of a role")?;
    let mut items = example.dict().unwrap_or_default().to_vec();
    items.retain(|(key, _)| !OF_EXAMPLES.contains(&key.as_str()) && key != "applies_when");
    put(&mut items, "default", Value::Bool(true));
    let edit = example.get("permission").and_then(|said| said.get("edit")).filter(|said| said.is_true());
    let mut edit = match edit {
        None => vec![("*".into(), text("ask"))],
        Some(Value::Dict(edit)) => edit.clone(),
        Some(_) => return wrong(format!("the example {name} has a permission.edit that is not an object")),
    };
    if !edit.iter().any(|(glob, _)| glob == "specs/**") {
        edit.insert(0, ("specs/**".into(), text("deny")));
    }
    put(&mut items, "permission", Value::Dict(vec![("edit".into(), Value::Dict(edit))]));
    put(&mut items, "soul", text(format!("{}/SOUL.md", folder(name))));
    Ok(Role { entry: Value::Dict(items), globs: None })
}

/// The implementer of a language, from the example of all of them.
pub fn of_language(base: &Role, name: &str, globs: &[String]) -> Role {
    let mut edit = vec![("specs/**".into(), text("deny")), ("feature_list.json".into(), text("ask"))];
    for glob in globs {
        // The approved spec and the list of features are not of who builds, whatever the answer says.
        if glob.starts_with("specs/") || glob == "feature_list.json" {
            warn(&format!("WARN: {name} does not get {glob}: an implementer never edits the spec nor the list of features"));
        } else {
            put(&mut edit, glob, text("allow"));
        }
    }
    put(&mut edit, "*", text("ask"));
    let label = name.strip_suffix("-implementer").unwrap_or(name);
    let mut items = base.entry.dict().unwrap_or_default().to_vec();
    let globs_said = Value::List(globs.iter().map(text).collect());
    for (key, value) in [
        ("name", text(name)),
        (
            "description",
            text(format!(
                "Implements approved tasks in {label} code ({}), with a test for every requirement. Never edits the spec.",
                globs.join(", ")
            )),
        ),
        ("role_file", text(format!("{}/SUBAGENT.md", folder(name)))),
        ("soul", text(format!("{}/SOUL.md", folder(name)))),
        ("applies_when", Value::Dict(vec![("file_glob".into(), globs_said)])),
        ("permission", Value::Dict(vec![("edit".into(), Value::Dict(edit))])),
    ] {
        put(&mut items, key, value);
    }
    Role { entry: Value::Dict(items), globs: Some(globs.to_vec()) }
}

/// The first line that is `key` with that value gets another one.
fn with_line(said: &str, is: impl Fn(&str) -> bool, new: &str) -> String {
    let mut new = Some(new);
    said.split('\n').map(|line| if is(line) { new.take().unwrap_or(line) } else { line }).collect::<Vec<_>>().join("\n")
}

fn named(said: &str, key: &str, old: &str, new: &str) -> String {
    let is = |line: &str| {
        line.strip_prefix(key).is_some_and(|rest| rest.starts_with(|c: char| c.is_whitespace()) && rest.trim() == old)
    };
    with_line(said, is, &format!("{key} {new}"))
}

/// The card and the soul of a role that are not there. One that is there stays: it is of the project, or of an apply that was cut.
pub fn cards(project: &Project, role: &Role) -> Found<Vec<Card>> {
    let (entry, name) = (&role.entry, needed(&role.entry, "name", "a role")?);
    let (file, soul) = (needed(entry, "role_file", "the role")?, format!("{}/SOUL.md", folder(name)));
    let description = entry.get("description").map(str_of).unwrap_or_default();
    let mut found = Vec::new();
    for (key, part, place) in [("name:", "SUBAGENT.md", file), ("agent:", "SOUL.md", soul.as_str())] {
        let source = format!("{}/{part}", folder(DEFAULT[1]));
        let from = if role.globs.is_some() && source != place { project.text(&source)? } else { None };
        let ready = from.map(|said| {
            let said = named(&said, key, DEFAULT[1], name);
            let quoted = |line: &str| {
                let rest = line.strip_prefix("description:").map(str::trim);
                rest.is_some_and(|rest| rest.len() > 1 && rest.starts_with('"') && rest.ends_with('"'))
            };
            if part == "SOUL.md" { said } else { with_line(&said, quoted, &format!("description: \"{description}\"")) }
        });
        if let Some(there) = project.text(place)? {
            if ready.is_some_and(|ready| ready != there) {
                warn(&format!("WARN: {place} was there already and stays as it is: read it, for it may not be of this role"));
            }
            continue;
        }
        let unwritten = ready.is_none();
        let content = match ready {
            Some(said) => said,
            None if part == "SOUL.md" => match project.text(&format!("{TEMPLATE}/{part}"))? {
                Some(said) => named(&said, key, "agent-template", name),
                None => format!("---\nagent: {name}\nversion: 1.0\n---\n\n## Identity\n\n{name}\n"),
            },
            None => match scaffold::card(project, entry)? {
                Some(Some(said)) => said,
                _ => return wrong(format!("the role {name} has no {place}, and there is no {TEMPLATE}/{part} to make it from")),
            },
        };
        found.push(Card { name: place.into(), content, unwritten });
    }
    Ok(found)
}

/// What is still of the template in the roles, for a person or an agent to write or take out. No exit code goes by it: today
/// nothing looks at it.
pub fn leftovers(project: &Project) -> Found<Vec<String>> {
    let mut found = Vec::new();
    let mut samples = Vec::new();
    for part in ["SUBAGENT.md", "SOUL.md"] {
        let said = project.text(&format!("{TEMPLATE}/{part}"))?.unwrap_or_default();
        samples.extend(lines(&said).map(strip).filter(|line| line.replace("[ ]", "").contains('[')).map(String::from));
    }
    samples.push("<!-- TODO: write this section -->".into());
    let mut listed = Vec::new();
    for role in list(&project.manifest, "subagents")? {
        let Some(name) = role.get("name").and_then(Value::text) else { continue };
        listed.push(name);
        let file = role.get("role_file").and_then(Value::text).unwrap_or_default();
        let soul = role.get("soul").and_then(Value::text).map_or_else(|| format!("{}/SOUL.md", folder(name)), String::from);
        for place in [file, &soul].into_iter().filter(|place| !place.is_empty()) {
            let said = project.text(place)?.unwrap_or_default();
            if let Some(at) = lines(&said).position(|line| samples.iter().any(|sample| sample == strip(line))) {
                found.push(format!("{place}:{}: it still has the text of agent-template: write it for this project", at + 1));
            }
        }
    }
    for key in project.manifest.dict().unwrap_or_default().iter().map(|(key, _)| key).filter(|key| key.starts_with("_template_"))
    {
        found.push(format!("{}: {key} is of the template: take it out by hand", base::files::MANIFEST));
    }
    for name in project.names(".agents/subagents")? {
        let card = format!("{}/SUBAGENT.md", folder(&name));
        if name != "agent-template"
            && project.root.join(folder(&name)).is_dir()
            && !listed.contains(&name.as_str())
            && project.bytes(&card)?.is_some()
        {
            found.push(format!("{card}: this role is in no list of the manifest: add it, or delete its folder"));
        }
    }
    Ok(found)
}
