//! Apply a put/take request in the order of the release catalogue. A blank
//! parameter still requests a modules plan, even when it changes no names.
use crate::catalogue::{catalogue, present};
use crate::inventory::selection;
use crate::json::Value;
use crate::module_choices;
use crate::text::quoted;
use crate::trouble::{Found, Trouble, wrong};
use crate::values::dict;
use std::collections::HashSet;

pub(super) struct Wanted {
    pub names: Vec<String>,
    pub list: String,
    pub blocked: bool,
    pub fields: Vec<(String, Value)>,
}

pub(super) fn wanted(root: &str, release: &str, put: Option<&str>, take: Option<&str>) -> Found<Wanted> {
    let modules = catalogue(release)?;
    let every: Vec<_> = modules.iter().map(|m| m.name.as_str()).collect();
    let before = selection(root, &modules)?;
    let had = |name: &str| before.as_ref().is_none_or(|names| names.iter().any(|n| n == name));
    fn split(text: Option<&str>) -> Vec<&str> {
        text.unwrap_or_default().split(',').filter(|s| !s.is_empty()).collect()
    }
    let mut come = split(put);
    let mut leave = split(take);
    let mut seen = HashSet::new();
    let mut repeated = false;
    let mut unknown = vec![];
    for &name in come.iter().chain(&leave) {
        repeated |= !seen.insert(name);
        if !every.contains(&name) {
            unknown.push(quoted(name))
        }
    }
    if repeated || !unknown.is_empty() {
        let reason =
            if unknown.is_empty() { "repeats a module".into() } else { format!("names no module with {}", unknown.join(", ")) };
        return wrong(format!("the change {reason}; valid modules: {}", every.join(", ")));
    }
    let needs = come
        .iter()
        .flat_map(|name| modules.iter().find(|m| m.name == *name).unwrap().needs.iter().map(String::as_str))
        .collect::<Vec<_>>();
    come.extend(needs);
    let dependents = modules
        .iter()
        .filter(|m| m.needs.iter().any(|n| leave.contains(&n.as_str())))
        .map(|m| m.name.as_str())
        .collect::<Vec<_>>();
    leave.extend(dependents);
    let names: Vec<String> =
        every.iter().filter(|n| (had(n) || come.contains(n)) && !leave.contains(n)).map(|n| n.to_string()).collect();
    let (asked, can) = module_choices::of(root, &modules, present(root, &modules).as_ref());
    let mut needs = vec![];
    for name in leave {
        if had(name)
            && let Some(Value::Dict(fields)) = asked.get(name)
        {
            let mut fields = fields.clone();
            fields.push(("module".into(), name.into()));
            needs.push(Value::Dict(fields));
        }
    }
    let mut about = vec![];
    for module in &modules {
        let get = |key: &str| module.entry.get(key).cloned().ok_or_else(|| Trouble::Other(quoted(key)));
        about.push((module.name.clone(), dict!("purpose" => get("purpose")?, "commands" => get("commands")?)));
    }
    let list = if names.is_empty() { "none".into() } else { names.join(",") };
    let blocked = !needs.is_empty();
    let fields = vec![
        ("list".into(), (&list).into()),
        ("can".into(), can.into()),
        ("needs".into(), needs.into()),
        ("about".into(), Value::Dict(about)),
    ];
    Ok(Wanted { names, list, blocked, fields })
}
