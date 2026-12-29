//! A single FIFO per server. The helper owns the inter-panel lock from
//! revalidation through exit, even if this process dies in the meantime.
use super::{
    Answers, Local,
    act::{Ready, Response, refused},
    text,
};
use crate::json::Value;
use crate::process::Commands;
use crate::sync::{guarded, locked};
use crate::values::dict;
use std::collections::{HashMap, HashSet, VecDeque};
use std::sync::{Arc, Condvar, Mutex};
use std::time::SystemTime;

const KEPT: usize = 100;

#[derive(Default)]
pub(super) struct Book {
    pub rows: Vec<Local>,
    pub ready: HashMap<String, Ready>,
    pub looked: VecDeque<(String, String)>,
    pub closed: bool,
    working: bool,
    following: usize,
}

pub(super) struct Queue {
    pub book: Mutex<Book>,
    pub previews: Commands,
    pub execution: Commands,
    finished: Condvar,
}
impl Default for Queue {
    fn default() -> Self {
        Self { book: Mutex::default(), previews: Commands::new(4), execution: Commands::new(1), finished: Condvar::new() }
    }
}

fn set(row: &mut Value, key: &str, value: Value) {
    if let Value::Dict(fields) = row {
        if let Some((_, v)) = fields.iter_mut().find(|(k, _)| k == key) {
            *v = value
        } else {
            fields.push((key.to_owned(), value))
        }
    }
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
        self.previews.stop();
        drop(self.finished.wait_while(locked(&self.book), |b| b.working || b.following != 0));
    }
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
        let apart = |job: &Ready| text(&job.request, "action").is_some_and(|s| super::act::ORDERS.contains(&s));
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
        book.trim();
        (200, dict!("actions"=>book.result(&ids).unwrap()))
    }

    fn follow(&self, job: Ready) {
        let queue = &self.actions.queue;
        let mut answered = false;
        let _ = guarded(|| {
            let (command, bytes) = self.action_command(&job.request, Some(&job.ticket))?;
            super::follower::listen(
                command,
                bytes,
                || locked(&queue.book).closed,
                |result| {
                    let mut book = locked(&queue.book);
                    if let Some(row) = book.rows.iter_mut().find(|r| text(&r.summary, "id") == text(&job.ticket, "code")) {
                        row.finish(result);
                        answered = true;
                    }
                },
            );
            self.projects.changed(text(&job.request, "project")?);
            Some(())
        });
        let mut book = locked(&queue.book);
        if !answered && let Some(row) = book.rows.iter_mut().find(|r| text(&r.summary, "id") == text(&job.ticket, "code")) {
            row.finish(dict!("state"=>"lost"));
        }
        book.following -= 1;
        book.trim();
        queue.finished.notify_all();
    }

    fn work(&self) {
        let queue = &self.actions.queue;
        loop {
            let job = {
                let mut book = locked(&queue.book);
                let Some(row) = book.rows.iter_mut().find(|r| r.job.is_some()) else {
                    book.working = false;
                    queue.finished.notify_all();
                    return;
                };
                set(&mut row.summary, "state", "running".into());
                row.job.take().unwrap()
            };
            let id = text(&job.ticket, "code");
            let result = guarded(|| self.run_action(&job)).ok().flatten().unwrap_or_else(|| dict!("state"=>"lost"));
            let mut book = locked(&queue.book);
            if let Some(row) = book.rows.iter_mut().find(|r| text(&r.summary, "id") == id) {
                row.finish(result);
            }
            book.trim();
        }
    }

    fn run_action(&self, job: &Ready) -> Option<Value> {
        let root = text(&job.request, "project")?;
        let name = text(&job.request, "action")?;
        let said = self.action_helper(&job.request, Some(&job.ticket));
        let render = said.as_ref().and_then(|r| r.get("rendered"));
        self.keep_render(root, render.unwrap_or(&Value::Null), 0);
        if !matches!(name, "plan" | "modules-plan") {
            self.projects.changed(root);
        }
        said.filter(|r| matches!(text(r, "state"), Some("pass" | "fail" | "limit" | "lost" | "refused")))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ticket(name: &str) -> Ready {
        Ready {
            request: dict!("action"=>name,"project"=>"/fixture"),
            preview: dict!("code"=>"one","action"=>name,"project"=>"/fixture"),
            ticket: dict!("code"=>"one"),
            made: SystemTime::now(),
        }
    }

    #[test]
    fn submit_checks_expiry_and_closure_even_without_another_preview() {
        let server = Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None));
        let queue = &server.actions.queue;
        queue.execution.stop();
        let mut job = ticket("start");
        job.made -= std::time::Duration::from_secs(601);
        locked(&queue.book).ready.insert("one".into(), job);
        let ask = dict!("codes"=>vec!["one"]);
        assert_eq!(server.act(ask.clone()), refused("code"));
        assert!(locked(&queue.book).rows.is_empty());
        queue.close();
        assert_eq!(server.act(ask), refused("closing"));
    }

    #[test]
    fn a_run_even_with_a_lost_reply_invalidates_just_its_project() {
        let server = Answers::new(crate::projects::Projects::idle("/fixture"), None);
        server.actions.queue.execution.stop();
        assert!(server.run_action(&ticket("start")).is_none());
        assert_eq!(server.projects.revision("/fixture"), 1);
        assert_eq!(server.projects.revision("/other"), 0);
    }

    #[test]
    fn stop_waits_even_when_only_an_order_is_running() {
        use std::time::{Duration, Instant};
        let queue = Arc::new(Queue::default());
        locked(&queue.book).following = 1;
        let worker = queue.clone();
        let (send, receive) = std::sync::mpsc::channel();
        let thread = std::thread::spawn(move || {
            worker.stop();
            send.send(()).unwrap();
        });
        let until = Instant::now() + Duration::from_secs(3);
        while !locked(&queue.book).closed {
            assert!(Instant::now() < until);
            std::thread::yield_now();
        }
        let premature = receive.recv_timeout(Duration::from_millis(100));
        locked(&queue.book).following = 0;
        queue.finished.notify_all();
        assert_eq!(premature, Err(std::sync::mpsc::RecvTimeoutError::Timeout));
        receive.recv_timeout(Duration::from_secs(3)).unwrap();
        thread.join().unwrap();
    }

    #[test]
    fn retain_live_rows_and_trim_the_oldest_finished_first() {
        let mut book = Book::default();
        for n in 0..=KEPT {
            let state = if n == 0 {
                "running"
            } else if n == 1 {
                "waiting"
            } else {
                "fail"
            };
            book.rows.push(Local { summary: dict!("id"=>&n.to_string(),"state"=>state), command: None, output: None, job: None });
        }
        book.trim();
        assert_eq!(book.rows.len(), KEPT);
        assert!(book.result(&["0", "1", "3", "100"]).is_some());
        assert!(book.result(&["2"]).is_none());
    }
}
