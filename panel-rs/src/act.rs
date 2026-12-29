//! Issued names and the command environment come only from the server.
//! A request has no way to supply a command, a working directory or a seal.
use super::{Answers, text};
use crate::json::{Json, Value, parse, parse_bytes};
use crate::sync::locked;
use crate::values::dict;
use std::sync::Arc;
use std::time::{Duration, SystemTime};

const CORE: &[&str] = &[
    "approve",
    "start",
    "answer",
    "verify",
    "verify-again",
    "add",
    "remove",
    "plan",
    "modules-plan",
    "update",
    "modules",
    "undo",
    "take",
    "keep",
];
pub(super) const ORDERS: &[&str] = &["order", "order-new", "order-more", "order-stop"];
const CREATE: &[&str] = &["create", "create-agree", "create-finish", "create-own"];

pub(super) struct Ready {
    pub request: Value,
    pub preview: Value,
    pub ticket: Value,
    pub made: SystemTime,
}

impl Ready {
    pub fn fresh(&self, now: SystemTime) -> bool {
        now.duration_since(self.made).is_ok_and(|age| age <= Duration::from_secs(600))
    }
}

pub(super) type Response = (u16, Value);

pub(super) fn refused(why: &str) -> Response {
    (409, dict!("why" => why))
}

fn mark(row: &Value) -> Value {
    Value::List(
        ["folder", "place", "programs", "hooks", "why"].iter().map(|k| row.get(k).cloned().unwrap_or(Value::Null)).collect(),
    )
}

impl Answers {
    pub(crate) fn looked(&self, said: &Value) {
        let mut book = locked(&self.actions.queue.book);
        for one in said.get("found").and_then(Value::list).unwrap_or(std::slice::from_ref(said)) {
            if let Some(folder) = text(one, "folder")
                && text(one, "can") == Some("add")
            {
                book.looked.retain(|(f, _)| f != folder);
                book.looked.push_back((folder.to_owned(), crate::digest::sha256(mark(one).to_json().as_bytes())));
                if book.looked.len() > 1000 {
                    book.looked.pop_front();
                }
            }
        }
    }

    fn issued(&self, request: &Value) -> Value {
        let get = |key| text(request, key).unwrap_or_default();
        let root = get("project");
        let known = self.projects.known(root);
        let raw = known.as_ref().map(|one| &one.raw);
        let name = get("feature");
        let item = raw.and_then(|r| r.features.iter().find(|f| f.key == name));
        let report = {
            let held = locked(&self.reports);
            let id = get("report");
            held.get(id)
                .filter(|_| held.listed(root).iter().any(|r| r == id))
                .map(|r| dict!("path"=> &r.path, "row"=>parse(&r.to_json())))
        };
        let mut names = vec![];
        for (kind, key) in [
            ("release", "release"),
            ("plan", "plan"),
            ("modules plan", "plan"),
            ("modules", "modules"),
            ("before modules", "modules"),
            ("take", "file"),
            ("keep", "file"),
            ("update", "update"),
            ("through", "through"),
        ] {
            if request.get(key).is_some() && self.listed_update(root, kind).iter().any(|n| n == get(key)) {
                names.push(kind.to_owned());
            }
        }
        if self.issued_current(root, get("current"), get("file")) {
            names.push("current".into());
        }
        if self.listed_spec(root, get("digest"), get("tasks")) {
            names.extend(["digest".to_string(), "tasks".to_string()]);
        }
        if self.listed_commit(root).flatten().as_deref() == Some(get("commit")) {
            names.push("commit".into());
        }
        if report.is_some() {
            names.push("report".into());
        }
        if item.is_some() {
            names.push("feature".into());
        }
        let looked = locked(&self.actions.queue.book).looked.iter().find(|(f, _)| f == root).map(|(_, m)| m.clone());
        if looked.is_some() {
            names.push("looked".into());
        }
        let started = std::path::absolute(crate::text::path(&self.projects.started)).ok();
        let path = ORDERS.contains(&get("action")).then(|| crate::text::from_os(&std::env::var_os("PATH").unwrap_or_default()));
        let cached = (get("action") == "order-stop" && known.is_some()).then(|| self.projects.cached_roots());
        dict!("cached"=>cached.as_deref(),"path"=>path.as_deref(),"git"=>raw.and_then(|r|r.git),"orders"=>self.pages.has("orders"),
            "home"=>self.home.as_deref(), "places"=>self.creation.offered(root), "names"=>names.as_slice(),"looked"=>looked.as_deref(), "report"=>report, "feature"=>item.and_then(|f|parse(&f.to_json())),
            "trees"=>raw.and_then(|r|parse(&r.worktrees.to_json())), "log"=>raw.and_then(|r|r.log.as_ref()),
            "started"=>started.as_deref().and_then(|p|p.to_str()),"create"=>self.pages.has("create"))
    }

    pub(super) fn action_command(&self, request: &Value, ticket: Option<&Value>) -> Option<(std::process::Command, Vec<u8>)> {
        let mut cmd = crate::look::helper(concat!(
            include_str!("look.py"),
            include_str!("step.py"),
            include_str!("place.py"),
            include_str!("cli_help.py"),
            include_str!("act.py"),
            "ORDER_ENTRY = r'''",
            include_str!("order_entry.py"),
            "'''\n",
            include_str!("optional_actions.py"),
            include_str!("execute.py")
        ))
        .ok()?;
        let path = std::env::join_paths([
            std::path::Path::new(env!("PANEL_PYTHON")).parent()?,
            std::path::Path::new(env!("PANEL_GIT")).parent()?,
            std::path::Path::new("/usr/bin"),
            std::path::Path::new("/bin"),
        ])
        .ok()?;
        cmd.env("PATH", path)
            .env("GIT_ALLOW_PROTOCOL", "")
            .env("GIT_TERMINAL_PROMPT", "0")
            .env("PYTHONDONTWRITEBYTECODE", "1")
            .env("GIT_CONFIG_NOSYSTEM", "1")
            .env("GIT_CONFIG_GLOBAL", "/dev/null");
        for name in ["XDG_CACHE_HOME", "XDG_STATE_HOME", "SMFF_ORDER", "LANG", "LC_ALL", "TZ"] {
            if let Some(s) = std::env::var_os(name) {
                cmd.env(name, s);
            }
        }
        // Only a private execution pipe carries these bytes. They never
        // become the reader's environment, a preview, argv or a turn.
        let environment = ticket.map(|_| {
            use crate::text::from_os;
            Value::Dict(std::env::vars_os().map(|(k, v)| (from_os(&k), Value::Text(from_os(&v)))).collect())
        });
        let data = dict!("environment"=>environment,"request"=>request.clone(),"issued"=>self.issued(request),"ticket"=>ticket.cloned(),
            "parent"=>i64::from(std::process::id()));
        Some((cmd, data.to_json().into_bytes()))
    }

    pub(super) fn action_helper(&self, request: &Value, ticket: Option<&Value>) -> Option<Value> {
        let (cmd, data) = self.action_command(request, ticket)?;
        let queue = &self.actions.queue;
        let (commands, seconds) = if ticket.is_some() { (&queue.execution, 1110) } else { (&queue.previews, 25) };
        match commands.execute_with_input(cmd, "panel action", seconds, Some(data)) {
            Ok((true, out, _)) => parse_bytes(&out),
            Err(crate::error::Trouble::Late(_)) if ticket.is_none() => Some(dict!("why"=>"slow")),
            _ => None,
        }
    }

    pub(crate) fn act(self: &Arc<Self>, request: Value) -> Response {
        if let Some([(field, codes)]) = request.dict()
            && field == "codes"
        {
            return self.submit(codes);
        }
        if request.get("action").is_none() {
            return refused("request");
        }
        let name = text(&request, "action").unwrap_or_default();
        let enabled = CORE.contains(&name)
            || self.pages.has("orders") && ORDERS.contains(&name)
            || self.pages.has("create") && CREATE.contains(&name);
        if !enabled {
            return refused("action");
        }
        if locked(&self.actions.queue.book).closed {
            return refused("closing");
        }
        let reply = self.action_helper(&request, None);
        self.finish_preview(request, reply)
    }

    fn finish_preview(&self, request: Value, reply: Option<Value>) -> Response {
        // Shutdown can interrupt a running preview or race its successful reply.
        let mut book = locked(&self.actions.queue.book);
        if book.closed {
            return refused("closing");
        }
        let Some(reply) = reply else { return refused("system") };
        let Some(preview) = reply.get("preview") else {
            let status = if reply.get("status") == Some(&Value::Int(400)) { 400 } else { 409 };
            let why = text(&reply, "why").unwrap_or("system");
            if why == "cli"
                && let Some(folder) = text(&reply, "excluded")
            {
                return (status, dict!("why"=>why, "excluded"=>folder));
            }
            return (status, dict!("why"=>why));
        };
        let (Some(ticket), Some(code)) = (reply.get("ticket"), text(preview, "code")) else { return refused("system") };
        let now = SystemTime::now();
        book.ready.retain(|_, r| r.fresh(now));
        // A second preview from the Yes button must not silently replace
        // a changed file merely because the displayed argv still matches.
        let mut changed = false;
        book.ready.retain(|_, r| {
            // Accepted requests are flat objects of strings. The order
            // of fields on the wire is not part of the confirmation.
            let same = r
                .request
                .dict()
                .zip(request.dict())
                .is_some_and(|(a, b)| a.len() == b.len() && a.iter().all(|(k, v)| request.get(k) == Some(v)));
            let stale = same && r.ticket.get("seal") != ticket.get("seal");
            changed |= stale && ["command", "text", "open", "tasks"].iter().all(|k| r.preview.get(k) == preview.get(k));
            !stale
        });
        if changed {
            return refused("changed");
        }
        book.ready.insert(code.to_owned(), Ready { request, preview: preview.clone(), ticket: ticket.clone(), made: now });
        (200, preview.clone())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn server() -> Arc<Answers> {
        Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None))
    }

    #[test]
    fn the_reader_has_no_personal_or_system_git_configuration() {
        let (reader, _) = server().action_command(&dict!("action"=>"verify"), None).unwrap();
        let env: std::collections::HashMap<_, _> =
            reader.get_envs().filter_map(|(k, v)| Some((k.to_str()?, v?.to_str()?))).collect();
        assert_eq!(env.get("GIT_CONFIG_GLOBAL"), Some(&"/dev/null"));
        assert_eq!(env.get("GIT_CONFIG_NOSYSTEM"), Some(&"1"));
    }

    #[test]
    fn only_a_folder_offered_for_add_is_remembered() {
        let answers = server();
        answers.looked(&dict!("found"=>vec![
            dict!("folder"=>"/one","can"=>"add"),
            dict!("folder"=>"/two","can"=>"remove"),
            dict!("folder"=>"/three","can"=>Value::Null),
        ]));
        let book = locked(&answers.actions.queue.book);
        assert_eq!(book.looked.len(), 1);
        assert_eq!(book.looked[0].0, "/one");
    }

    #[test]
    fn no_new_preview_after_closing() {
        let answers = server();
        answers.stop();
        assert_eq!(answers.act(dict!("action"=>"remove","project"=>"/fixture")), refused("closing"));
    }

    #[test]
    fn closing_during_preview_discards_the_code() {
        let answers = server();
        let reply = dict!("preview"=>dict!("code"=>"unused"),"ticket"=>dict!("seal"=>"before"));
        answers.close_actions();
        assert_eq!(answers.finish_preview(Value::Null, Some(reply)), refused("closing"));
        assert!(locked(&answers.actions.queue.book).ready.is_empty());
    }

    #[test]
    fn codes_expire_by_wall_time_both_directions() {
        let now = SystemTime::now();
        let token = Ready { request: Value::Null, preview: Value::Null, ticket: Value::Null, made: now };
        assert!(token.fresh(now + Duration::from_secs(600)));
        assert!(!token.fresh(now + Duration::from_secs(601)));
        assert!(!token.fresh(now - Duration::from_secs(1)));
    }
}
