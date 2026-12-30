//! Eligibility is a new read of the worktree that owns the list. Never infer
//! approval from the cached feature or from a different copy of its spec.
use std::path::Path;

use orders::left::{Left, left};

use super::spec_text::Snapshot;
use crate::features::FEATURE_LIST;
use crate::files::{MANIFEST, TEXT, is_file, is_link, is_there, join, load, mark, read_bytes, real, word};
use crate::json::Value;
use crate::raw::{Feature, Raw};
use crate::record::record;
use crate::text::{decoded, path, visible, word_of};
use crate::trouble::{Found, wrong};
use crate::values::{dict, text as field};
pub(crate) use desk::records::{entry, list};

record! {
    #[derive(Default)]
    Decision {
        status: Option<String>, can: Option<&'static str>, why: Option<&'static str>, said: Option<String>,
        folder: String, id: Option<String>, approval: Option<Value>, hook: Option<String>, order: Option<String>,
        digest: Option<String>, tasks: Option<String>, hidden: usize, name: Option<String>
    }
}

fn limited(value: Option<&Value>, limit: usize) -> Option<String> {
    if matches!(value, Some(Value::Int(i64::MIN))) {
        return None;
    }
    word(value, limit)
}

fn check_directory(folder: &str, id: &str, name: &str, snapshot: &Snapshot) -> Found<()> {
    let specs = join(&real(folder), "specs");
    let primary = join(&specs, &format!("{id}-{name}"));
    let legacy = join(&specs, name);
    let expected = if !is_there(&primary) && is_there(&legacy) { legacy } else { primary };
    if real(&expected) != expected {
        return wrong("spec directory must not be redirected by a symlink");
    }
    for name in super::TEXTS {
        let path = join(&expected, &format!("{name}.md"));
        if is_link(&path) || !is_file(&path) {
            return wrong(format!("missing spec artifact: {name}.md"));
        }
    }
    if expected != snapshot.directory {
        if expected.eq_ignore_ascii_case(&snapshot.directory) {
            return wrong("the feature list and the displayed spec directory differ in capitalization");
        }
        return wrong("the workflow selected a different spec directory");
    }
    if !snapshot.unchanged() {
        return wrong("the spec changed while it was read");
    }
    if let Some(error) = &snapshot.error {
        return Err(error.clone());
    }
    Ok(())
}

fn person(root: &str) -> Option<String> {
    let listed = crate::list::name().ok().flatten().and_then(|name| limited(Some(&name), 200));
    listed.or_else(|| word_of(&decoded(&crate::panel_git::run(root, &["config", "user.name"]).ok()?), 200))
}

fn order(raw: &Raw, folder: &str, entry: &Value) -> Found<Option<String>> {
    let Some(log) = &raw.log else { return Ok(None) };
    let ledger = join(log, "orders/.approvals");
    if matches!(path(&ledger).symlink_metadata(), Err(e) if e.kind() == std::io::ErrorKind::NotFound) {
        return Ok(None);
    }
    // An error is no permission to start.
    Ok(left(path(log).parent().unwrap_or(Path::new("/")), &path(folder), entry)?.map(|left| {
        match left {
            Left::Order => "order",
            Left::Moved => "moved",
        }
        .into()
    }))
}

/// A feature as the list of a folder says it now.
pub(crate) fn listed(folder: &str, id: &str) -> Found<Value> {
    entry(&list(folder)?, Some(id)).cloned()
}

fn hook(entry: &Value) -> Option<String> {
    let hook = entry.get("pending_hook").filter(|h| h.dict().is_some())?;
    let value = hook.get("error").filter(|v| v.is_true()).or_else(|| hook.get("event"));
    let text = match value {
        Some(Value::Text(s)) => s.clone(),
        v => crate::inventory::written(v),
    };
    let start = text.char_indices().rev().nth(1999).map_or(0, |(at, _)| at);
    Some(visible(&text[start..], true))
}

impl Decision {
    fn state(&mut self, raw: &Raw, item: &Feature, folders: &[String], snapshot: &Snapshot) -> Found<()> {
        self.why = Some("list");
        let folder = &item.worktree;
        let list = load(&join(folder, FEATURE_LIST), folders)?;
        let entry = entry(&list, item.id.as_deref())?;
        let (id, name) = (field(entry, "id").unwrap(), field(entry, "name").unwrap());
        self.status = limited(entry.get("status"), 50);
        self.hook = hook(entry);
        // The ledger still matters when the page for sending orders is disabled.
        self.order = order(raw, folder, entry)?;
        self.why = None;
        if self.status.as_deref() != Some("spec_ready") || entry.get("sdd") == Some(&Value::Bool(false)) {
            return Ok(());
        }
        if !is_file(&join(folder, ".agents/bootstrap.sh")) {
            self.why = Some("tool");
            return Ok(());
        }
        if item.spec_in.as_deref().map(real) != Some(real(folder)) {
            self.why = Some("apart");
            return Ok(());
        }
        self.why = Some("spec");
        check_directory(folder, id, name, snapshot)?;
        let Some((digest, tasks)) = &snapshot.pair else { return Ok(()) };
        let manifest = load(&join(folder, MANIFEST), folders)?;
        if manifest.dict().is_none() {
            return wrong("the manifest is not an object");
        }
        let policy = manifest.get("team_policy").filter(|p| p.is_true());
        let record = policy.and_then(|_| load(&join(folder, &format!("progress/work/{name}.json")), folders).ok());
        let approval =
            if policy.is_some() { record.as_ref().and_then(|r| r.get("approval")) } else { entry.get("spec_approval") };
        self.why = None;
        if let Some(record) = approval
            && let Some(by) = limited(record.get("reviewer"), 200)
        {
            let stands = self.order.is_none()
                && field(record, "spec_digest") == Some(digest)
                && field(record, "task_digest") == Some(tasks);
            self.approval = Some(dict!("by" => &by, "stands" => stands));
            if stands {
                self.can = Some("start");
                return Ok(());
            }
        }
        if policy.is_some() {
            self.why = Some("retired");
        } else if crate::catalogue::of_program(folder, None) == Some(true)
            || read_bytes(&join(folder, ".agents/lib/workflow_cli.py"), TEXT, folders)
                .is_ok_and(|bytes| bytes.windows(b"'--spec-digest'".len()).any(|part| part == b"'--spec-digest'"))
        {
            self.can = Some("approve");
            self.name = person(&raw.root);
        } else {
            self.why = Some("old");
        }
        Ok(())
    }
}

pub(super) fn decide(raw: &Raw, item: &Feature, folders: &[String], snapshot: &Snapshot) -> Decision {
    let mut row = Decision { folder: item.worktree.clone(), id: item.id.clone(), hidden: snapshot.hidden, ..Decision::default() };
    let mut files = [FEATURE_LIST, MANIFEST, ".agents/bootstrap.sh", ".agents/lib/workflow_cli.py"]
        .map(|name| join(&item.worktree, name))
        .to_vec();
    if let Some(log) = &raw.log {
        files.push(join(log, "orders/.approvals"));
    }
    if let Some(name) = &item.name
        && crate::files::plain_path(name)
    {
        files.push(join(&item.worktree, &format!("progress/work/{name}.json")));
    }
    let marks = || files.iter().map(|p| mark(p)).collect::<Vec<_>>();
    let before = marks();
    if let Err(e) = row.state(raw, item, folders, snapshot) {
        row.said = Some(visible(&e.why(), false));
    }
    if let Some((digest, tasks)) = &snapshot.pair {
        let still_selected = || {
            let (Some(id), Some(name)) = (&item.id, &item.name) else { return false };
            check_directory(&item.worktree, id, name, snapshot).is_ok()
        };
        let decided = row.can.is_some() || row.why == Some("retired");
        if !snapshot.unchanged() || marks() != before || (decided && !still_selected()) {
            return Decision { why: Some("spec"), folder: row.folder, id: row.id, hidden: row.hidden, ..Decision::default() };
        }
        row.digest = Some(digest.clone());
        row.tasks = Some(tasks.clone());
    }
    row
}
