//! What the adapters and the templates can name: the manifest, with the text of each role and command, and the stack.
use base::error::{Found, wrong};
use base::files::MANIFEST;
use base::json::{Json, Value};
use base::text::strip;
use kernel::optional;
use kernel::python::str_of;

use crate::project::{Project, json, list, needed, put, text};
use crate::scaffold;
use crate::stack::Stack;

pub struct Context {
    pub values: Value,
    pub stack: Vec<String>,
    /// Role cards that are missing, and that a render makes: (path, content).
    pub cards: Vec<(String, String)>,
    pub warned: Vec<String>,
}

impl Context {
    pub fn get(&self, name: &str) -> &Value {
        self.values.get(name).unwrap_or(&Value::Null)
    }

    pub fn list(&self, name: &str) -> &[Value] {
        self.get(name).list().unwrap_or_default()
    }
}

/// Values of `over` win, dictionary by dictionary.
fn merged(base: &Value, over: &Value) -> Value {
    let (Value::Dict(base), Value::Dict(over)) = (base, over) else { return over.clone() };
    let mut found = base.clone();
    for (name, value) in over {
        let value = base.iter().find(|(known, _)| known == name).map_or_else(|| value.clone(), |(_, old)| merged(old, value));
        put(&mut found, name, value);
    }
    Value::Dict(found)
}

/// Without the YAML at its start: each adapter writes its own.
pub fn body(text: &str) -> &str {
    let rest = text.strip_prefix("---\n").and_then(|_| text[4..].find("\n---\n").map(|end| &text[end + 9..]));
    rest.unwrap_or(text)
}

/// The text of a role or a command, inside what its CLI reads: an agent saves one turn each time. A missing one leaves `pointer`.
fn inline(project: &Project, name: &str, pointer: String) -> Found<String> {
    let said = if name.is_empty() { None } else { project.text(name)? };
    Ok(said.map(|said| strip(body(&said)).to_owned()).filter(|said| !said.is_empty()).unwrap_or(pointer))
}

fn entry(of: &Value, what: &str) -> Found<Vec<(String, Value)>> {
    needed(of, "name", what)?;
    Ok(of.dict().unwrap_or_default().to_vec())
}

fn said(of: &Value, name: &str) -> String {
    of.get(name).map(str_of).unwrap_or_default()
}

struct Steering {
    global: Vec<Value>,
    by_role: Vec<(String, Value)>,
    all: Vec<Value>,
}

fn steering(manifest: &Value) -> Found<Steering> {
    let (mut global, mut by_role) = (Vec::new(), Vec::<(String, Vec<Value>)>::new());
    for one in list(manifest, "steering")? {
        let file = text(needed(one, "file", "an entry of steering[]")?);
        let roles: Vec<&str> = match one.get("applies_to") {
            None => vec!["*"],
            Some(Value::Text(role)) => vec![role],
            Some(Value::List(roles)) => roles.iter().filter_map(Value::text).collect(),
            Some(_) => return wrong(format!("{MANIFEST}: applies_to of steering[] is not a list")),
        };
        if roles.contains(&"*") {
            global.push(file);
            continue;
        }
        for role in roles {
            match by_role.iter_mut().find(|(known, _)| known == role) {
                Some((_, files)) => files.push(file.clone()),
                None => by_role.push((role.into(), vec![file.clone()])),
            }
        }
    }
    let mut all = global.clone();
    for file in by_role.iter().flat_map(|(_, files)| files) {
        if !all.contains(file) {
            all.push(file.clone());
        }
    }
    Ok(Steering { global, by_role: by_role.into_iter().map(|(role, files)| (role, Value::List(files))).collect(), all })
}

fn roles(project: &Project, stack: &Stack, cards: &mut Vec<(String, String)>, warned: &mut Vec<String>) -> Found<Vec<Value>> {
    let mut found = Vec::new();
    for role in list(&project.manifest, "subagents")? {
        let (mut items, name) = (entry(role, "a role of subagents[]")?, said(role, "name"));
        let soul = role.get("soul").map_or_else(|| format!(".agents/subagents/{name}/SOUL.md"), str_of);
        let soul = project.text(&soul)?.unwrap_or_default();
        let file = said(role, "role_file");
        let pointer = format!("**Full role:** read `{file}` in full and follow it strictly.");
        let made = if scaffold::applies(stack, role)? { scaffold::card(project, role)? } else { None };
        let whole = match made {
            // It is in the first render, and not only in the next one, or that would change.
            Some(Some(card)) => {
                let whole = strip(body(&card)).to_owned();
                cards.push((file, card));
                whole
            }
            Some(None) => {
                warned.push(format!("WARN: {file} is missing, and there is no agent-template to make it from"));
                pointer
            }
            None => inline(project, &file, pointer)?,
        };
        let section = if soul.is_empty() { String::new() } else { format!("\n## Agent Soul\n\n{soul}") };
        for (key, value) in [("soul_content", soul), ("soul_section", section), ("role_inline", whole)] {
            put(&mut items, key, Value::Text(value));
        }
        found.push(Value::Dict(items));
    }
    Ok(found)
}

fn commands(project: &Project, warned: &mut Vec<String>) -> Found<Vec<Value>> {
    let mut found = Vec::new();
    for command in list(&project.manifest, "commands")? {
        let (mut items, file) = (entry(command, "a command of commands[]")?, said(command, "body_file"));
        // Without its body it would only tell the agent to read a file that is not there.
        if let Some(module) = optional::owner(&file, &project.catalogue)
            && !project.has_module(module)?
        {
            warned.push(format!(
                "Skipped /{}: {file} belongs to the module '{module}', which is not installed; a command of your own needs \
                 another file",
                said(command, "name")
            ));
            continue;
        }
        let pointer = format!("Read `{file}` and execute the workflow described there.");
        let whole = inline(project, &file, pointer.clone())?;
        let description = match command.get("description") {
            None => "\"\"".into(),
            Some(said @ Value::Text(_)) => json(said)?.replace('\x7f', "\\u007f"),
            Some(other) => other.to_json(),
        };
        let toml = if whole.contains("'''") { pointer } else { whole.clone() };
        for (key, value) in [("inline", whole), ("inline_toml", toml), ("description_toml", description)] {
            put(&mut items, key, Value::Text(value));
        }
        found.push(Value::Dict(items));
    }
    Ok(found)
}

pub fn build(project: &Project) -> Found<Context> {
    let (manifest, looked) = (&project.manifest, Stack::new(&project.root));
    if manifest.get("subagents").is_none() {
        return wrong(format!("{MANIFEST} has no subagents[]"));
    }
    let stack = looked.detected(list(manifest, "project_detect")?)?;
    let (mut cards, mut warned) = (Vec::new(), Vec::new());
    let roles = roles(project, &looked, &mut cards, &mut warned)?;
    let commands = commands(project, &mut warned)?;
    let named = |name: &str| roles.iter().find(|role| role.get("name").and_then(Value::text) == Some(name));

    let mut permission = named("implementer").and_then(|role| role.get("permission")).cloned().unwrap_or(Value::Dict(Vec::new()));
    let mut extra = Vec::new();
    for apply in stack.iter().filter_map(|rule| rule.get("apply")) {
        extra.extend_from_slice(list(apply, "add_skills")?);
        if let Some(over) = apply.get("implementer_permission_overrides").filter(|over| over.is_true()) {
            permission = merged(&permission, over);
        }
    }
    let mut skills: Vec<Value> = Vec::new();
    for one in manifest.get("skills").map_or(Ok(&[][..]), |skills| list(skills, "paths"))?.iter().chain(&extra) {
        if !skills.contains(one) {
            skills.push(one.clone());
        }
    }
    let default = manifest.get("default_agent").and_then(Value::text).filter(|name| named(name).is_some()).unwrap_or_default();
    let labels: Vec<Value> = stack.iter().map(|rule| rule.get("label").cloned().unwrap_or_else(|| text("?"))).collect();
    let steering = steering(manifest)?;
    let stack = labels.iter().map(str_of).collect();
    let values = [
        ("manifest", manifest.clone()),
        ("root", text(&project.place)),
        ("default_agent", text(default)),
        ("instructions", Value::List(list(manifest, "instructions")?.to_vec())),
        ("skills_paths", Value::List(skills)),
        ("subagents", Value::List(roles)),
        ("commands", Value::List(commands)),
        ("implementer_permission", permission),
        ("stack_labels", Value::List(labels)),
        ("extra_skills", Value::List(extra)),
        ("steering_global", Value::List(steering.global)),
        ("steering_per_agent", Value::Dict(steering.by_role)),
        ("steering_all", Value::List(steering.all)),
        ("steering", Value::List(list(manifest, "steering")?.to_vec())),
    ];
    let values = Value::Dict(values.into_iter().map(|(name, value)| (name.into(), value)).collect());
    Ok(Context { values, stack, cards, warned })
}
