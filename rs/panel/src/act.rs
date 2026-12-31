//! What the page asks to be done: first a preview with a code, and the code runs it. A request has no way to supply a command, a
//! working directory or a seal.
use super::{Answers, text};
use crate::json::Value;
use crate::sync::locked;
use crate::values::dict;
use std::sync::Arc;
use std::time::{Duration, SystemTime};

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

impl Answers {
    /// What would run, with its seal.
    pub(super) fn whole(self: &Arc<Self>, request: &Value) -> Option<Value> {
        self.checked(request).or_else(|| self.prepared(request))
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
        if name.starts_with("talk-") && self.pages.has("talk") {
            return self.talked(&request).map_or_else(|why| refused(&why.why()), |said| (200, said));
        }
        let enabled = match name {
            name if super::orders_made::is_order(name) && !self.pages.has("orders") => false,
            name if super::create_made::is_create(name) && !self.pages.has("create") => false,
            name if name.starts_with("room-") && !self.pages.has("room") => false,
            name => super::prepare::is_known(name),
        };
        if !enabled {
            return refused("action");
        }
        if locked(&self.actions.queue.book).closed {
            return refused("closing");
        }
        let reply = self.whole(&request);
        self.finish_preview(request, reply)
    }

    /// Why a folder that was seen cannot be added now; None for one that can, and for any other action.
    pub(super) fn checked(&self, request: &Value) -> Option<Value> {
        let folder = text(request, "project").filter(|_| text(request, "action") == Some("add"))?;
        if !self.looks.looked().iter().any(|seen| seen == folder) {
            return None;
        }
        let why = self.looks.check(folder).map_or(Some("system"), |said| said.err())?;
        Some(dict!("why" => why))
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
#[path = "../tests/unit/act.rs"]
mod tests;
