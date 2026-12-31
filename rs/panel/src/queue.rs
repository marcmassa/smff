//! One FIFO per server. Recheck each action on its project's turn, then pass it to a separate process.
use super::{
    Answers, Local,
    act::{Ready, Response, refused},
    text,
};
use crate::json::Value;
use crate::supervise::{self, GRACE};
use crate::sync::{guarded, locked, within};
use crate::turns::{self, no};
use crate::values::Said;
use crate::values::dict;
pub(super) use crate::values::set;
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Condvar, Mutex};
use std::time::SystemTime;

const KEPT: usize = 100;

#[derive(Default)]
pub(super) struct Book {
    pub rows: Vec<Local>,
    pub ready: HashMap<String, Ready>,
    pub closed: bool,
    working: bool,
    following: usize,
}

#[derive(Default)]
pub(super) struct Queue {
    pub book: Mutex<Book>,
    finished: Condvar,
}

impl Local {
    fn waiting(job: Ready) -> Self {
        let field = |key| job.preview.get(key).cloned().unwrap_or(Value::Null);
        let summary = dict!("id"=>field("code"),"action"=>field("action"),"project"=>field("project"),
            "feature"=>job.ticket.get("feature").cloned(),"state"=>"waiting","why"=>Value::Null,
            "since"=>Value::Null,"seconds"=>Value::Null,"pid"=>Value::Null,"open"=>Value::Null);
        Self { summary, command: text(&job.preview, "command").map(str::to_string), output: None, job: Some(job) }
    }
    fn finish(&mut self, said: Value) {
        if let Value::Dict(fields) = said {
            for (key, value) in fields {
                match key.as_str() {
                    "output" => self.output = value.text().map(str::to_string),
                    "state" | "why" | "since" | "seconds" | "pid" | "open" | "recorded" => set(&mut self.summary, &key, value),
                    _ => {}
                }
            }
        }
    }
}

impl Book {
    fn pending_cleanup(&self, root: &str) -> bool {
        self.rows.iter().filter_map(|row| row.job.as_ref()).any(|job| cleanup(job) == Some(root))
    }

    fn row(&mut self, id: Option<&str>) -> Option<&mut Local> {
        self.rows.iter_mut().find(|row| text(&row.summary, "id") == id)
    }

    fn trim(&mut self) {
        let mut excess = self.rows.len().saturating_sub(KEPT);
        self.rows.retain(|row| {
            if excess == 0 || matches!(text(&row.summary, "state"), Some("waiting" | "running")) {
                return true;
            }
            excess -= 1;
            false
        });
    }

    fn result(&self, ids: &[&str]) -> Option<Vec<Value>> {
        ids.iter()
            .map(|id| self.rows.iter().find(|row| text(&row.summary, "id") == Some(*id)).map(|r| r.summary.clone()))
            .collect()
    }
}

impl Queue {
    pub fn close(&self) -> (bool, bool) {
        let mut book = locked(&self.book);
        book.closed = true;
        book.ready.clear();
        for row in &mut book.rows {
            if row.job.take().is_some() {
                row.finish(dict!("state"=>"refused","why"=>"closing"));
            }
        }
        (book.working, book.following > 0)
    }

    pub fn stop(&self) {
        self.close();
        drop(self.finished.wait_while(locked(&self.book), |b| b.working || b.following != 0));
    }
}

fn cleanup(job: &Ready) -> Option<&str> {
    if !text(&job.request, "action")?.starts_with("room-") {
        return None;
    }
    text(&job.request, "project")
}

impl Answers {
    pub(crate) fn close_actions(&self) -> (bool, bool) {
        self.actions.queue.close()
    }

    pub(super) fn submit(self: &Arc<Self>, codes: &Value) -> Response {
        let Some(codes) = codes.list().filter(|v| (1..=KEPT).contains(&v.len())) else { return refused("request") };
        let Some(ids) = codes.iter().map(Value::text).collect::<Option<Vec<_>>>() else { return refused("request") };
        if ids.iter().collect::<HashSet<_>>().len() != ids.len() {
            return refused("request");
        }
        let mut book = locked(&self.actions.queue.book);
        if let Some(mut rows) = book.result(&ids) {
            // The supervisor publishes its PID, start and blockers on
            // the turn. Never hold the queue while consulting the disk.
            drop(book);
            if rows.iter().any(|r| text(r, "state") == Some("running")) {
                let snapshot = self.actions.told();
                for row in &mut rows {
                    if let Some(now) = snapshot.rows.iter().find(|r| text(r, "id") == text(row, "id")) {
                        row.clone_from(now);
                    }
                }
            }
            return (200, dict!("actions"=>rows));
        }
        if book.closed {
            return refused("closing");
        }
        let now = SystemTime::now();
        if !ids.iter().all(|id| book.ready.get(*id).is_some_and(|r| r.fresh(now))) {
            return refused("code");
        }
        let apart = |job: &Ready| text(&job.request, "action").is_some_and(super::orders_made::is_order);
        // One order that was confirmed twice begins once: orders wait for no turn, where that would be seen.
        let what = |job: &Ready| apart(job).then(|| ["what", "where"].map(|name| job.ticket.get(name).cloned()));
        let given: Vec<_> = ids.iter().filter_map(|id| what(&book.ready[*id])).collect();
        let is_twice = (1..given.len()).any(|at| given[..at].contains(&given[at]));
        if is_twice {
            return refused("request");
        }
        if !book.working && ids.iter().any(|id| !apart(&book.ready[*id])) {
            let answers = self.clone();
            if std::thread::Builder::new().name("actions".into()).spawn(move || answers.work()).is_err() {
                return refused("system");
            }
            book.working = true;
        }
        for id in &ids {
            let job = book.ready.remove(*id).unwrap();
            let separate = apart(&job);
            let mut row = Local::waiting(job);
            if separate {
                let job = row.job.take().unwrap();
                row.finish(dict!("state"=>"running", "since"=>crate::clock::now()));
                let answers = self.clone();
                if std::thread::Builder::new().name("order".into()).spawn(move || answers.follow(job)).is_ok() {
                    book.following += 1;
                } else {
                    row.finish(dict!("state"=>"refused","why"=>"system"));
                }
            }
            book.rows.push(row);
        }
        book.ready.retain(|_, job| what(job).is_none_or(|what| !given.contains(&what)));
        book.trim();
        (200, dict!("actions"=>book.result(&ids).unwrap()))
    }

    fn follow(self: &Arc<Self>, job: Ready) {
        let queue = &self.actions.queue;
        let mut answered = false;
        let _ = guarded(|| {
            let mut reply = |mut said: Value| {
                if said.get("state").is_none() {
                    set(&mut said, "state", "refused".said());
                }
                let mut book = locked(&queue.book);
                if let Some(row) = book.row(text(&job.ticket, "code")) {
                    row.finish(said);
                    answered = true;
                }
            };
            match self.same(&job) {
                Err(why) => reply(why),
                Ok(now) => {
                    let ready = now.get("ticket")?;
                    let field = |name: &str| ready.get(name).cloned();
                    let running = dict!("action" => text(&job.request, "action"), "project" => text(&job.request, "project"), "feature" => field("feature"));
                    let order = dict!("command" => field("command"), "pins" => field("pins"), "text" => field("text"), "running" => running);
                    let mut command = crate::process::again("order").ok()?;
                    command.env("PATH", crate::text::path(text(ready, "path")?));
                    desk::follower::listen(command, &order, || locked(&queue.book).closed, reply);
                }
            }
            self.projects.changed(text(&job.request, "project")?);
            Some(())
        });
        let mut book = locked(&queue.book);
        if !answered && let Some(row) = book.row(text(&job.ticket, "code")) {
            row.finish(dict!("state"=>"lost"));
        }
        book.following -= 1;
        book.trim();
        queue.finished.notify_all();
    }

    fn work(self: &Arc<Self>) {
        let queue = &self.actions.queue;
        loop {
            let job = {
                let mut book = locked(&queue.book);
                let Some(row) = book.rows.iter_mut().find(|r| r.job.is_some()) else {
                    book.working = false;
                    queue.finished.notify_all();
                    return;
                };
                set(&mut row.summary, "state", "running".said());
                row.job.take().unwrap()
            };
            let id = text(&job.ticket, "code");
            let result = guarded(|| self.run_action(&job)).ok().flatten().unwrap_or_else(|| dict!("state"=>"lost"));
            let mut book = locked(&queue.book);
            if let Some(row) = book.row(id) {
                row.finish(result);
            }
            if let Some(root) = cleanup(&job)
                && !book.pending_cleanup(root)
            {
                room::resume(root);
            }
            book.trim();
        }
    }

    fn run_action(self: &Arc<Self>, job: &Ready) -> Option<Value> {
        let (root, name) = (text(&job.request, "project")?, text(&job.request, "action")?);
        let refused = |mut why: Value| {
            set(&mut why, "state", "refused".said());
            why
        };
        if let Some(root) = cleanup(job) {
            room::pause(root);
        }
        let said = self.in_turn(job).map_or_else(refused, |said| self.ended(job, said));
        if !matches!(name, "plan" | "modules-plan") {
            self.projects.changed(root);
        }
        Some(said).filter(|r| matches!(text(r, "state"), Some("pass" | "fail" | "limit" | "lost" | "refused")))
    }

    /// Runs it, or says why nothing ran. All is looked at again with the turn taken: nothing of another panel comes in between.
    fn in_turn(self: &Arc<Self>, job: &Ready) -> Result<Value, Value> {
        let (request, ticket) = (&job.request, &job.ticket);
        let (root, name) = (text(request, "project").unwrap_or_default(), text(request, "action").unwrap_or_default());
        // No version of a project says that an order can decide for the person.
        if std::env::var_os("SMFF_ORDER").is_some_and(|order| !order.is_empty())
            && matches!(name, "approve" | "answer" | "create-agree")
        {
            return Err(no("order"));
        }
        let place = match ticket.get("where").and_then(Value::list) {
            Some([Value::Int(disk), Value::Int(number)]) => Some((*disk as u64, *number as u64)),
            Some(_) => return Err(no("gone")),
            None => None,
        };
        let (Some(what), Some(made)) = (text(ticket, "what"), ticket.get("made").and_then(turns::number)) else {
            return Err(no("system"));
        };
        let (own, said) = (root.to_string(), what.to_string());
        let turn =
            within(if place.is_some() { root } else { "" }, 5, move || turns::take(&own, place, &said, made)).map_err(no)??;
        let now = self.same(job)?;
        let ready = now.get("ticket").unwrap_or(&Value::Null);
        let field = |name: &str| ready.get(name).cloned();
        let open = now.get("preview").and_then(|preview| preview.get("open")).cloned();
        let running = dict!("id" => text(ticket, "code"), "action" => name, "project" => root, "feature" => field("feature"), "state" => "running",
            "why" => Value::Null, "since" => Value::Null, "seconds" => Value::Null, "pid" => Value::Null, "open" => open, "what" => what);
        let minutes = ready.get("minutes").and_then(turns::number).ok_or_else(|| no("system"))?;
        // Who follows the command asks Git for the log. The command has the PATH of the person, but for one that says another.
        let mut listed = crate::list::unresolved().unwrap_or_else(|_| self.projects.cached_roots());
        listed.push(root.into());
        let tools = crate::text::from_os(&self.projects.excluded(&listed).paths(&[]));
        let order = dict!("running" => running, "ended" => Value::Dict(turn.ended.clone()), "command" => field("command"), "folder" => field("folder"),
            "text" => field("text"), "seconds" => Value::Float(minutes * 60.0), "grace" => Value::Float(GRACE), "log" => field("log"),
            "logged" => field("logged"), "whys" => field("whys"), "path" => field("path"), "tools" => tools.as_str());
        let queue = &self.actions.queue;
        let said = supervise::start(turn, &order, |row| {
            let mut book = locked(&queue.book);
            if let Some(one) = book.row(text(ticket, "code")) {
                one.finish(row);
            }
        });
        match said {
            Some(said) if said.get("state").is_none() => Err(said),
            said => Ok(said.unwrap_or_else(|| dict!("state" => "lost"))),
        }
    }

    /// What it is now, once looked at again; why not when it is not what was shown.
    fn same(self: &Arc<Self>, job: &Ready) -> Result<Value, Value> {
        let now = self.whole(&job.request).ok_or_else(|| no("system"))?;
        let (name, ticket) = (text(&job.request, "action").unwrap_or_default(), &job.ticket);
        let Some(ready) = now.get("ticket") else {
            return Err(match (now.get("status"), text(&now, "why"), text(&now, "excluded")) {
                (Some(Value::Int(400)), ..) => no("system"), // a list that cannot be read
                (_, Some("name"), _) if !matches!(name, "add" | "create") => no("gone"),
                (_, Some("cli"), Some(folder)) => dict!("why" => "cli", "output" => format!("PATH — {folder}")),
                (_, why, _) => no(why.unwrap_or("system")),
            });
        };
        let is_same = |field| ready.get(field).is_some() && ready.get(field) == ticket.get(field);
        if !["what", "seal", "command", "folder", "text"].into_iter().all(is_same) {
            return Err(no("changed"));
        }
        if locked(&self.actions.queue.book).closed { Err(no("closing")) } else { Ok(now) }
    }

    /// What is left to do when it ended: a decision says whether it was recorded, and a plan what it would change.
    fn ended(&self, job: &Ready, said: Value) -> Value {
        let name = text(&job.request, "action").unwrap_or_default();
        if super::change::is_change(name) {
            return Self::change_ended(name, said);
        }
        if let Some(given) = job.ticket.get("given").filter(|given| given.dict().is_some())
            && matches!(name, "approve" | "start")
        {
            let root = text(&job.request, "project").unwrap_or_default();
            let known = self.projects.known(root);
            let (mut said, own, given) = (said, name.to_string(), given.clone());
            let work = move || Self::recorded(known.as_ref().map(|one| &*one.raw), &own, &given);
            set(&mut said, "recorded", within(root, 5, work).unwrap_or(Value::Null));
            return said;
        }
        said
    }
}

#[cfg(test)]
#[path = "../tests/unit/queue.rs"]
mod tests;
