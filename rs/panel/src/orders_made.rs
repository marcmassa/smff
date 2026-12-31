//! The orders to an agent CLI: what each one would run and what must be the same when it does. The panel starts its own program, whose
//! `order` checks again what was shown (`orders::shown`). What the person wrote goes only by its input: no part of it is an option.
use std::cell::RefCell;

use orders::cli::{Cli, Session};
use orders::copies::shared;
use orders::place::{Id, Orders};
use orders::program::{Print, Programs};
use orders::record::{May, limit};
use orders::shown::Shown;

use super::{
    Answers,
    prepare::{Made, is_usable},
    text,
};
use crate::bridge::Excluded;
use crate::files::{join, real};
use crate::help::find;
use crate::json::Value;
use crate::open::{fleet, open_in};
use crate::seal::Seal;
use crate::text::{from_os, path};
use crate::turns::no;
use crate::values::dict;
use desk::orders::ask;

/// What acts in the folder of an order, besides what Git has.
const INPUTS: &str = ".agents hooks check.sh feature_list.json AGENTS.md CLAUDE.md .codex .mcp.json";

pub(super) fn is_order(name: &str) -> bool {
    name.starts_with("order")
}

/// What an order needs besides the words of its command.
pub(super) struct Order {
    /// What must be the same when it starts.
    pub pins: Value,
    pub minutes: Option<f64>,
    /// All that the CLI gets, when it is more than what the person wrote.
    pub whole: Option<String>,
    folder: String,
    /// That of the order that is continued or stopped.
    record: Option<String>,
}

impl Answers {
    /// The folder that the copies of a project share, if its log is still the one that was read. Git is not asked: an order can be
    /// stopped when that does not answer.
    pub(in super::super) fn shared(&self, root: &str) -> Result<String, Value> {
        let (top, common) = shared(&path(root)).map_err(|_| no("gone"))?;
        let common = from_os(common.as_os_str());
        let log = self.projects.known(root).and_then(|read| read.raw.log.clone());
        // Without its log it was not read well, and its files say it now.
        let is_same = log.is_none_or(|log| log == join(&common, "smff") || log == join(root, ".harness"));
        if is_same && top == path(root) { Ok(common) } else { Err(no("gone")) }
    }

    pub(super) fn ordered(&self, name: &str, request: &Value, excluded: &Excluded) -> Result<Made, Value> {
        let get = |field| text(request, field).unwrap_or_default();
        let (root, system) = (get("project"), |_| no("system"));
        let exe = from_os(std::env::current_exe().map_err(|_| no("system"))?.as_os_str());
        let common = self.shared(root)?;
        let paths = excluded.paths(&[]);
        let own = Orders::of(&path(&common)).map_err(|_| no("gone"))?;
        let given = get("order");
        if !given.is_empty() && Id::new(given).is_err() {
            return Err(no("name"));
        }
        let one = own.as_ref().filter(|_| !given.is_empty()).map(|own| own.find(given));
        let is_broken = matches!(one, Some(Err(_)));
        let shown = Shown::Is(RefCell::default());
        let made = |shown: Shown, mut words: Vec<String>, folder: &str, minutes: Option<f64>| {
            words.insert(0, "order".into());
            let Shown::Is(pins) = shown else { return Err(no("system")) };
            let place = own.as_ref().filter(|_| !given.is_empty()).map(|own| from_os(own.folder().join(given).as_os_str()));
            let order =
                Order { pins: Value::Dict(pins.into_inner()), minutes, whole: None, folder: folder.into(), record: place };
            Ok(Made {
                folder: "/".into(),
                program: Some(exe.clone()),
                words,
                order: Some(order),
                path: Some(from_os(&paths)),
                ..Made::default()
            })
        };
        let state = |id: &str| ask(&paths, ["state", &common, id], None).map_err(system);
        let is = |row: &Value, name: &str| row.get(name) == Some(&Value::Bool(true));
        if name == "order-stop" {
            let Some(own) = own.as_ref().filter(|_| one.is_some()) else { return Err(no("name")) };
            let id = Id::new(given).map_err(|_| no("name"))?;
            let now = state(given).map_err(|why| if is_broken { no("order-record") } else { why })?;
            if text(&now, "state") != Some("running") && !is(&now, "left") {
                return Err(no("over"));
            }
            shown.folder(&path(root)).and_then(|()| shown.stop(own, &id)).map_err(|_| no("gone"))?;
            return made(shown, vec![format!("--stop={}", id.as_str()), format!("--folder={root}")], root, None);
        }

        if !is_usable(get("text")) || !is_usable(get("minutes")) {
            return Err(no("value"));
        }
        let known = self.projects.known(root).ok_or_else(|| no("name"))?;
        let (is_new, is_more) = (name == "order-new", name == "order-more");
        let may = match if is_new { "write" } else { get("may") } {
            "read" => May::Read,
            "write" => May::Write,
            _ => return Err(no("name")),
        };
        let one = match one.filter(|_| is_more) {
            Some(one) => Some(one.map_err(|_| no("order-record"))?),
            None if is_more => return Err(no("name")),
            None => None,
        };
        let (cli, folder) = match &one {
            Some((id, record)) => {
                // Git says it: by another process, that finds none in a project.
                let Ok(Value::Text(folder)) = ask(&paths, ["folder", &common, id.as_str()], None) else { return Err(no("gone")) };
                (record.get("cli").text().unwrap_or_default(), folder)
            }
            None => (get("cli"), get("folder").to_string()),
        };
        let cli = Cli::new(cli).map_err(|_| no("name"))?;
        let is_copy = known.raw.worktrees.iter().any(|tree| tree.there && real(&tree.path) == folder);
        if !is_copy || real(&folder) != folder {
            return Err(no(if is_more { "gone" } else { "name" }));
        }
        let minutes = get("minutes").trim().parse().ok().and_then(|minutes| limit(minutes).ok()).ok_or_else(|| no("minutes"))?;
        let feature = Some(get("feature")).filter(|key| !key.is_empty());
        let feature = match feature.map(|key| known.raw.features.iter().find(|item| item.key == key)) {
            Some(item) => Some(item.and_then(|item| item.id.clone()).ok_or_else(|| no("name"))?),
            None => None,
        };

        let is_spec = is_new || one.as_ref().is_some_and(|(_, record)| *record.get("new") == Value::Bool(true));
        let excluded_by = |folder: Option<String>| dict!("why" => "cli", "excluded" => folder);
        let (programs, _): (Programs, _) = find(cli, excluded).map_err(excluded_by)?;
        let is_closed = || crate::sync::locked(&self.actions.queue.book).closed;
        let checked = programs.usable(cli, may, is_spec, &is_closed).map_err(|_| no("cli"))?;
        if let Some((id, record)) = &one {
            let is_whole = record.get("session").text().is_some_and(|said| Session::new(said).is_ok());
            if !is_whole || text(&state(id.as_str())?, "state") == Some("running") {
                return Err(no("session"));
            }
            // What it was given is never made more by going on with it, but by a yes of its own: this one.
            shown.prior(id, record).map_err(system)?;
        }
        if ask(&paths, ["taken", &common, &folder], None).map_err(|_| no("unsure"))? != Value::Bool(false) {
            return Err(no("order"));
        }
        let mut open = if may == May::Write { open_in(root, fleet(self.home.as_deref())) } else { Vec::new() };
        if open.iter().any(|one| one.what == "unfinished") {
            return Err(no("unfinished"));
        }
        // An order or a verification has another folder. What is not known is said.
        open.retain(|one| matches!(one.what, "session" | "unknown" | "log"));

        let whole = if is_new {
            let brief = ask(&paths, ["brief", &folder, ""], None).map_err(system)?;
            let brief = brief.text().ok_or_else(|| no("system"))?;
            shown.brief(brief).map_err(system)?;
            Some(orders::new::whole(get("text").as_bytes(), brief))
        } else {
            None
        };
        shown.folder(&path(&folder)).map_err(|_| no("gone"))?;
        shown
            .prompt(whole.as_deref().unwrap_or(get("text").as_bytes()))
            .and_then(|()| shown.program(&checked))
            .map_err(system)?;
        checked.same().map_err(|_| no("changed"))?;
        let mut words = match &one {
            Some((id, _)) => vec![format!("--resume={}", id.as_str())],
            None => vec![format!("--cli={}", cli.as_str())],
        };
        words.extend([format!("--may={}", may.as_str()), format!("--folder={folder}"), format!("--minutes={minutes}")]);
        words.extend(is_new.then(|| "--new-feature".to_string()));
        words.extend(feature.as_ref().map(|id| format!("--feature={id}")));
        let mut made = made(shown, words, &folder, Some(minutes))?;
        (made.open, made.feature, made.path) = (open, feature, Some(from_os(&programs.path)));
        if let Some(order) = &mut made.order {
            order.whole = whole.map(|said| String::from_utf8_lossy(&said).into_owned());
        }
        Ok(made)
    }
}

/// What acts in an order besides the program: it is looked at when it is shown and just before it starts.
pub(super) fn inputs(seal: &mut Seal, root: &str, order: &Order) -> Result<(), Value> {
    let exe = std::env::current_exe().ok().and_then(|exe| Print::of(&exe).ok()).ok_or_else(|| no("system"))?;
    seal.add(dict!("program" => format!("{exe:?}"), "pins" => order.pins.clone()));
    seal.folder(root)?;
    if order.pins.get("stop").is_some() {
        return Ok(()); // it waits for nothing of the project, and an order that changes its record is stopped
    }
    if let Some(record) = &order.record {
        for name in ["order.json", "tools"] {
            seal.include(&path(&join(record, name)))?;
        }
    }
    let common = seal.repository(&path(root), false)?;
    if order.folder != root {
        seal.folder(&order.folder)?;
        if common.is_none() || seal.repository(&path(&order.folder), false)? != common {
            return Err(no("gone"));
        }
    }
    let folder = path(&order.folder);
    for name in INPUTS.split(' ') {
        seal.include(&folder.join(name))?;
    }
    // The worktrees of Claude are other copies, with work of their own.
    let own = folder.join(".claude");
    let mut names: Vec<_> = own.read_dir().into_iter().flatten().flatten().map(|one| one.file_name()).collect();
    names.sort();
    for name in names.iter().filter(|name| *name != "worktrees") {
        seal.include(&own.join(name))?;
    }
    if own.is_symlink() { Err(no("changed")) } else { Ok(()) }
}
