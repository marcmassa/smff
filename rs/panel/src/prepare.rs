//! What an action would run, with its seal: for the list of projects, what a person decides, the update of a project, the orders and a new project. Nothing runs here.
use std::sync::Arc;

use super::{
    Answers,
    change::is_change,
    create_made::{create_inputs, is_create},
    decide::check_copy,
    orders_made::{Order, inputs, is_order},
    text,
};
use crate::digest::sha256;
use crate::files::{MANIFEST, join, real, responds};
use crate::inventory::INVENTORY;
use crate::json::{Json, Value, parse};
use crate::open::Open;
use crate::seal::{Seal, there};
use crate::sync::within;
use crate::text::{from_os, path, readable, shown, unseen};
use crate::turns::{moment, no, which};
use crate::values::dict;

/// One that a table of this file knows.
struct Action {
    name: &'static str,
    fields: &'static [&'static str],
    /// Whether it takes the turn of the list, and not that of its project.
    of_list: bool,
    minutes: i64,
    logged: bool,
}

/// The rest of the row of one that takes the turn of its project and leaves a line.
const fn decision(name: &'static str, fields: &'static [&'static str], minutes: i64) -> Action {
    Action { name, fields, of_list: false, minutes, logged: true }
}

const ACTIONS: [Action; 24] = [
    decision("room-free", &["project", "copy", "digest", "ignored"], 15),
    decision("room-builds", &["project", "copy", "digest", "ignored"], 15),
    decision("approve", &["project", "feature", "digest", "tasks", "read", "reviewer", "answers"], 2),
    decision("start", &["project", "feature"], 15),
    decision("verify", &["project", "commit"], 2),
    decision("verify-again", &["project", "commit"], 2),
    Action { name: "add", fields: &["project"], of_list: true, minutes: 1, logged: false },
    Action { name: "remove", fields: &["project"], of_list: true, minutes: 1, logged: false },
    decision("answer", &["project", "report", "text"], 2),
    // It changes nothing, so it leaves no line in the log.
    Action { logged: false, ..decision("plan", &["project", "release"], 2) },
    Action { logged: false, ..decision("modules-plan", &["project", "release", "modules"], 2) },
    decision("update", &["project", "release", "plan"], 15),
    decision("modules", &["project", "release", "modules", "plan"], 15),
    decision("undo", &["project", "update", "through"], 15),
    decision("take", &["project", "release", "file", "current"], 15),
    decision("keep", &["project", "file"], 15),
    decision("order", &["project", "cli", "may", "folder", "minutes", "feature", "text"], 0),
    decision("order-new", &["project", "cli", "folder", "minutes", "text"], 0),
    decision("order-more", &["project", "order", "may", "minutes", "text"], 0),
    decision("order-stop", &["project", "order"], 1),
    Action { name: "create", fields: &["project", "text"], of_list: true, minutes: 2, logged: false },
    decision("create-agree", &["project", "digest", "by"], 1),
    decision("create-finish", &["project", "clis"], 5),
    decision("create-own", &["project"], 1),
];

pub(super) fn is_known(name: &str) -> bool {
    ACTIONS.iter().any(|action| action.name == name)
}

/// What an action runs, before its seal.
#[derive(Default)]
pub(super) struct Made {
    /// Whose SMFF runs it, there.
    pub folder: String,
    /// What runs it, when it is not that SMFF.
    pub program: Option<String>,
    /// Where that looks for its programs, when it is out of every project.
    pub path: Option<String>,
    pub order: Option<Order>,
    pub words: Vec<String>,
    pub open: Vec<Open>,
    pub feature: Option<String>,
    /// The digest of the tasks that are approved.
    pub tasks: Option<String>,
    /// What has to be known when it ended.
    pub given: Option<Value>,
    pub log: Option<String>,
    /// The feature that is decided and the folder of its spec.
    pub spec: Option<(String, String)>,
    /// The one that is answered.
    pub report: Option<String>,
    /// Those of the release.
    pub files: Vec<String>,
}

/// Text that is seen and that a command can take.
pub(super) fn is_usable(said: &str) -> bool {
    !said.trim().is_empty() && !said.contains('\0') && crate::text::utf8(said).is_some_and(|whole| whole == said)
}

fn words_of(error: &crate::trouble::Trouble) -> Value {
    dict!("status" => 400_i64, "why" => error.why())
}

impl Answers {
    /// None for an action that there is not.
    pub(super) fn prepared(self: &Arc<Self>, request: &Value) -> Option<Value> {
        let name = text(request, "action")?;
        let action = ACTIONS.iter().find(|action| action.name == name)?;
        if !action.of_list && text(request, "project").is_some_and(|root| !responds(root)) {
            return Some(no("slow"));
        }
        let (answers, asked) = (self.clone(), request.clone());
        let work = move || answers.prepare(action, &asked).unwrap_or_else(|why| why);
        Some(within(&request.to_json(), 25, work).unwrap_or_else(no))
    }

    fn prepare(&self, action: &Action, request: &Value) -> Result<Value, Value> {
        let made = moment();
        let given = request.dict().unwrap_or_default();
        let is_whole = given.len() == action.fields.len() + 1 && action.fields.iter().all(|field| text(request, field).is_some());
        let (true, Some(root)) = (is_whole, text(request, "project")) else { return Err(no("request")) };
        let mut listed = Vec::new();
        let is_known = if action.name == "add" {
            self.looks.looked().iter().any(|folder| folder == root)
        } else {
            let mut folders = match crate::list::unresolved() {
                // An order can be stopped also when the list is torn.
                Err(_) if action.name == "order-stop" && self.projects.known(root).is_some() => self.projects.cached_roots(),
                said => said.map_err(|error| words_of(&error))?,
            };
            if folders.is_empty() {
                folders.push(self.projects.started.clone());
            }
            let leads = |one: &str| {
                let own = one.to_string();
                within(one, 2, move || real(&own)).is_ok_and(|led| led == root)
            };
            // To leave, the name is enough.
            let is_known = folders.iter().any(|one| one == root) && (action.name == "remove" || leads(root))
                || folders.iter().any(|one| leads(one));
            listed = folders;
            // One that is not there yet is known by the look that offered it.
            if action.name == "create" { self.creation.offered(root).is_some() } else { is_known }
        };
        if !is_known {
            return Err(no("name"));
        }
        let written = text(request, "text").unwrap_or_default();
        if action.name == "answer" && !is_usable(written) {
            return Err(no("value"));
        }
        let build = real(crate::checkout::folder());
        let excluded = || self.projects.excluded(listed.iter().chain([&root.to_string()]));
        let gate = self.gate(action.name, request, &|| excluded().paths(&[]))?;
        let of_panel = |words| Made { folder: build.clone(), words, ..Made::default() };
        let room = action.name.starts_with("room-");
        let now = match action.name {
            name if room => {
                let get = |key| text(request, key).unwrap_or_default();
                of_panel(room::command(name, root, get("copy"), get("digest"), get("ignored")).map_err(no)?)
            }
            "add" => of_panel(vec!["panel".into(), format!("--root={}", real(&self.projects.started)), format!("--add={root}")]),
            "remove" => of_panel(vec!["panel".into(), format!("--remove={root}")]),
            name if is_order(name) => self.ordered(name, request, &excluded())?,
            name if is_create(name) => self.created(name, request, &build, &excluded())?,
            name if is_change(name) => self.changed(name, request, &build)?,
            _ => self.decided(action.name, request, &build)?,
        };
        let bootstrap = join(&now.folder, ".agents/bootstrap.sh");
        let program = now.program.clone().map_or_else(|| vec!["bash".into(), bootstrap.clone()], |program| vec![program]);
        let command: Vec<String> = program.into_iter().chain(now.words.iter().cloned()).collect();
        if !command.iter().all(|word| is_usable(word)) {
            return Err(no("value"));
        }
        let line = command.iter().map(|word| shown(word)).collect::<Option<Vec<_>>>().filter(|_| !root.contains('\0'));
        let Some(line) = line.map(|words| words.join(" ")) else { return Err(no("value")) };
        let place = if action.of_list { None } else { Some(which(root).ok_or_else(|| no("gone"))?) };
        let of_list = |(field, _): &&(String, Value)| field != "action" && (action.of_list || field != "project");
        let mut fields: Vec<_> = given.iter().filter(of_list).cloned().collect();
        fields.sort_by(|one, other| one.0.cmp(&other.0));
        let what = sha256(Value::List(vec![Value::Text(action.name.into()), Value::Dict(fields)]).to_json().as_bytes());
        let order = now.order.as_ref();
        let minutes = order.and_then(|order| order.minutes).map_or(Value::Int(action.minutes), Value::Float);
        let preview = dict!("action" => action.name, "project" => root, "command" => line, "text" => readable(order.and_then(|order| order.whole.as_deref()).unwrap_or(written)), "hidden" => unseen(written),
            "minutes" => minutes.clone(), "runs" => order.is_none() && !action.of_list && !room && !matches!(action.name, "undo" | "take" | "keep" | "answer" | "create-agree" | "create-own"), "open" => parse(&now.open.to_json()),
            "tasks" => now.tasks.as_deref());
        let place =
            place.map_or(Value::Null, |(disk, number)| Value::List(vec![Value::Int(disk as i64), Value::Int(number as i64)]));
        let command = Value::List(command.into_iter().map(Value::Text).collect());

        let mut seal =
            Seal::new(dict!("shown" => preview.clone(), "command" => command.clone(), "where" => place.clone(), "what" => &what,
                "given" => now.given.clone(), "log" => now.log.as_deref(), "gate" => gate));
        if let Some(order) = order {
            inputs(&mut seal, root, order)?;
        } else if is_create(action.name) {
            create_inputs(&mut seal, action.name, root, &build, &now)?;
        } else {
            seal.folder(&build)?;
            for name in [".agents", INVENTORY] {
                seal.include(&path(&join(&build, name)))?;
            }
            if !crate::files::is_file(&bootstrap) {
                return Err(no("tool"));
            }
            self.inputs(&mut seal, action.name, request, &now, &build)?;
        }
        let seal = seal.done()?;
        let code = crate::secret::token(32).map_err(|_| no("system"))?;
        let mut preview = preview;
        if let Value::Dict(fields) = &mut preview {
            fields.insert(0, ("code".into(), Value::Text(code.clone())));
        }
        let whys = match action.name {
            "remove" => dict!("3" => "order"),
            "update" | "modules" | "undo" | "take" | "create-agree" => dict!("3" => "changed"),
            _ => dict!(),
        };
        Ok(
            dict!("preview" => preview, "ticket" => dict!("code" => code, "made" => Value::Float(made), "what" => what, "where" => place,
            "seal" => seal, "command" => command, "folder" => if room { "/" } else { &now.folder }, "text" => written, "minutes" => minutes, "pins" => order.map(|order| order.pins.clone()), "path" => now.path.as_deref(), "logged" => action.logged,
            "whys" => whys, "feature" => now.feature, "given" => now.given, "log" => now.log)),
        )
    }

    /// What acts besides this copy of SMFF.
    fn inputs(&self, seal: &mut Seal, name: &str, request: &Value, now: &Made, build: &str) -> Result<(), Value> {
        let root = text(request, "project").unwrap_or_default();
        let here = path(root);
        if name == "remove" {
            // One that is gone, or does not answer, can be taken off the list.
            let found = within(root, 5, move || there(&here)).unwrap_or(Ok(None))?;
            return found.map_or(Ok(()), |_| seal.folder(root));
        }
        seal.folder(root)?;
        let mut shared = None;
        if root != build || now.spec.is_some() {
            let raw = self.projects.known(root);
            let log = raw.as_ref().and_then(|one| one.raw.log.clone());
            let nested =
                raw.is_some_and(|one| one.raw.git == Some(false)) && log.as_ref().is_some_and(|log| log.ends_with("/smff"));
            let common = seal.repository(&here, nested)?;
            let own = common.as_ref().map_or_else(|| here.join(".harness"), |common| common.join("smff"));
            if log.is_some_and(|log| log != from_os(own.as_os_str())) {
                return Err(no("gone"));
            }
            shared = common;
        }
        if name.starts_with("room-") {
            return Ok(());
        }
        if is_change(name) {
            return Self::change_inputs(seal, name, request, build, &now.files);
        }
        if let Some(report) = &now.report {
            return seal.include(&path(report));
        }
        if name != "add" {
            if now.folder != root {
                check_copy(seal, root, &now.folder, shared.as_deref())?;
            }
            let place = path(&now.folder);
            for name in [".agents", INVENTORY] {
                seal.include(&place.join(name))?;
            }
            return match &now.spec {
                Some(spec) => Self::decision_inputs(seal, &now.folder, spec),
                None => seal.include(&place.join("check.sh")),
            };
        }
        seal.include(&here.join(INVENTORY))?;
        seal.include(&here.join(MANIFEST))
    }
}
