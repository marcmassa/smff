//! What can block a change, and sessions the person should know about.
//! Inspect only the shared log, local records and process table.
use crate::agents::{Kind, LIMIT};
use crate::clock::{moment, now};
use crate::events;
use crate::files::{MANIFEST, base_name, entries, is_file, join, load};
use crate::held::held;
use crate::json::{Json, Value};
use crate::log::events_of;
use crate::raw::Raw;
use crate::read::log_folder;
use crate::record::told;
use crate::refs::facts;
use crate::text::{clean_to, cut, squeezed, visible};
use crate::trouble::{Found, Notes, Trouble, wrong};
use crate::verifications;

#[path = "journals.rs"]
pub(crate) mod journals;

told! {
    Open { what: &'static str, who: Option<String>, since: Option<i64>, why: Option<String> }
}

impl Open {
    pub fn stops(&self) -> bool {
        matches!(self.what, "order" | "verification" | "unfinished" | "unknown")
    }

    fn one(what: &'static str, who: Option<&str>, since: Option<i64>) -> Self {
        Self { what, who: who.map(|name| visible(cut(name, 200), false)), since, why: None }
    }

    fn reason(what: &'static str, why: String) -> Self {
        Self { what, why: Some(why), who: None, since: None }
    }
}

fn running(said: &Value) -> Found<bool> {
    let bad = "it does not say which process runs it";
    let Some(Value::Int(pid)) = said.get("pid").filter(|pid| events::Kind::Count.holds(pid)) else { return wrong(bad) };
    if *pid == 0 {
        return wrong(bad);
    }
    let Some(since) = said.get("since").and_then(Value::text).and_then(moment) else {
        return if verifications::process_start(*pid).is_some() { wrong(bad) } else { Ok(false) };
    };
    Ok(verifications::process_alive(*pid, since) != Some(false))
}

fn order(name: &str, file: &str, home: &[String]) -> Found<Option<Open>> {
    let said = load(file, home)?;
    let Some(result) = said.get("result") else {
        return wrong(match said {
            Value::Dict(_) => "'result'",
            Value::List(_) => "list indices must be integers or slices, not str",
            Value::Text(_) => "string indices must be integers, not 'str'",
            Value::Int(_) | Value::Big(_) => "'int' object is not subscriptable",
            Value::Null => "'NoneType' object is not subscriptable",
            Value::Float(_) => "'float' object is not subscriptable",
            Value::Bool(_) => "'bool' object is not subscriptable",
        });
    };
    if result.text() != Some("running") || !running(&said)? {
        return Ok(None);
    }
    let feature = said.get("feature").filter(|value| value.is_true()).map(|value| match value {
        Value::Text(text) => text.clone(),
        Value::Bool(true) => "True".into(),
        other => other.to_json(),
    });
    let since = said.get("from").and_then(Value::text).and_then(moment);
    Ok(Some(Open::one("order", Some(feature.as_deref().unwrap_or(name)), since)))
}

fn orders(common: &str, found: &mut Vec<Open>) -> Found<()> {
    let home = [common.to_string()];
    let there = match entries(&join(common, "smff"), "orders", &home) {
        Err(Trouble::Missing(_)) => return Ok(()),
        result => result?,
    };
    for (name, folder) in there {
        if is_file(&folder) {
            continue;
        }
        let file = join(&folder, "order.json");
        match order(&name, &file, &home) {
            Ok(Some(one)) => found.push(one),
            Ok(None) | Err(Trouble::Missing(_)) => (),
            Err(error) => return wrong(format!("{file} cannot be used ({}). Delete it if no order runs", error.why())),
        }
    }
    Ok(())
}

fn verifying(root: &str, common: &str, raw: &Raw, found: &mut Vec<Open>) {
    let starts = verifications::unfinished(&raw.events, false);
    let last = &starts[starts.len().saturating_sub(verifications::OPEN)..];
    let before = found.len();
    for one in last.iter().filter(|one| verifications::alive(one) == Some(true)) {
        let commit = cut(one.commit.as_deref().unwrap_or_default(), 12);
        found.push(Open::one("verification", Some(commit), Some(one.from)));
    }
    if before == found.len() && held(&join(&verifications::place(root, Some(common)), "tree.lock")) {
        found.push(Open::one("verification", None, None));
    }
}

fn inspect(root: &str, fleet: bool) -> Found<Vec<Open>> {
    let repo = facts(root)?.repository;
    let common = repo.as_ref().map(|one| one.common.as_str());
    let mut notes = Notes::default();
    let (mut told, _, _) = events_of(&log_folder(root, common), &mut notes);
    if repo.as_ref().is_some_and(|one| one.nested) {
        told.retain(|one| one.worktree.as_deref() == Some(base_name(root)));
    }
    let mut raw = Raw::new(root.into(), String::new(), now());
    raw.events = told.into();
    let mut found = Vec::new();
    if let Some(common) = common {
        orders(common, &mut found)?;
        verifying(root, common, &raw, &mut found);
    }
    for name in journals::unfinished(root, fleet)? {
        found.push(Open::one("unfinished", Some(&name), None));
    }
    let manifest = load(&join(root, MANIFEST), &[root.to_string()])?;
    let lost = crate::hooks::unkept(root, Some(&manifest))
        .map(|(reason, _, why)| why.unwrap_or_else(|| reason.into()))
        .or_else(|| notes.problems.into_iter().next().map(|problem| problem.why));
    if let Some(why) = lost {
        found.push(Open::reason("log", why));
    }
    let now = now();
    for one in crate::swarm::worked(&raw, now) {
        if matches!(one.kind, Kind::Session { .. }) && one.span.to.is_none() && one.last >= now - LIMIT {
            found.push(Open::one("session", Some(&one.cli), Some(one.span.from)));
        }
    }
    Ok(found)
}

/// A failed inspection replaces the entire list. Fleet is a capability of the panel installation.
pub fn open_in(root: &str, fleet: bool) -> Vec<Open> {
    inspect(root, fleet).unwrap_or_else(|error| {
        let why = clean_to(&squeezed(error.said()), 2000);
        vec![Open::reason("unknown", visible(&why, false))]
    })
}

/// Optional update support belongs to the installation serving the page.
pub(crate) fn fleet(home: Option<&str>) -> bool {
    let Some(home) = home else { return false };
    let Ok(modules) = crate::catalogue::catalogue(home) else { return false };
    modules.iter().find(|module| module.name == "fleet").is_some_and(|module| {
        module.paths.iter().any(|name| name == ".agents/lib/update_journal.py")
            && module.paths.iter().all(|name| {
                let place = join(home, name);
                if name.ends_with('/') {
                    std::fs::read_dir(crate::text::path(&place)).is_ok_and(|mut items| items.next().is_some())
                } else {
                    is_file(&place)
                }
            })
    })
}
