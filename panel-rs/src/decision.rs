//! Eligibility is a new read of the worktree that owns the list. Never infer
//! approval from the cached feature or from a different copy of its spec.
use super::spec_text::Snapshot;
use crate::bridge;
use crate::features::FEATURE_LIST;
use crate::files::{MANIFEST, TEXT, is_file, is_link, is_there, join, load, mark, read_bytes, real, word};
use crate::json::Value;
use crate::raw::{Feature, Raw};
use crate::record::told;
use crate::text::{decoded, path, shown, visible, word_of};
use crate::trouble::{Found, wrong};
use crate::values::dict;

told! {
    #[derive(Default)]
    Decision {
        status: Option<String>, can: Option<&'static str>, why: Option<&'static str>, said: Option<String>,
        folder: String, id: Option<String>, approval: Option<Value>, roles: Vec<Option<String>>, people: Vec<Option<String>>,
        command: Option<String>, hook: Option<String>, order: Option<String>,
        digest: Option<String>, tasks: Option<String>, hidden: usize, name: Option<String>
    }
}

fn field<'a>(item: &'a Value, key: &str) -> Option<&'a str> {
    item.get(key)?.text()
}

fn limited(value: Option<&Value>, limit: usize) -> Option<String> {
    if matches!(value, Some(Value::Int(i64::MIN))) {
        return None;
    }
    word(value, limit)
}

fn entry<'a>(list: &'a Value, id: Option<&str>) -> Found<&'a Value> {
    let Some(items) = list.get("features").and_then(Value::list).filter(|v| v.iter().all(|i| i.dict().is_some())) else {
        return wrong("feature_list.json must be an object with a features array of objects");
    };
    let mut matching = items.iter().filter(|item| field(item, "id") == id);
    let Some(item) = matching.next().filter(|_| matching.next().is_none()) else {
        return wrong(format!("feature not found or duplicated: {}", id.unwrap_or("None")));
    };
    for key in ["id", "name"] {
        if !field(item, key).is_some_and(|s| {
            s.as_bytes().first().is_some_and(u8::is_ascii_alphanumeric)
                && s.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
        }) {
            return wrong(format!("feature {key} is not a safe identifier"));
        }
    }
    Ok(item)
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
    let listed = crate::list::load().ok().flatten().and_then(|list| limited(list.get("name"), 200));
    listed.or_else(|| word_of(&decoded(&crate::panel_git::run(root, &["config", "user.name"]).ok()?), 200))
}

fn order(raw: &Raw, folder: &str, id: &str) -> Found<Option<String>> {
    let Some(log) = &raw.log else { return Ok(None) };
    let ledger = join(log, "orders/.approvals");
    if matches!(path(&ledger).symlink_metadata(), Err(e) if e.kind() == std::io::ErrorKind::NotFound) {
        return Ok(None);
    }
    let paths = bridge::listed_paths(&raw.root, &bridge::folders(raw))?;
    let mut cmd = bridge::reader(include_str!("decision_order.py"), &paths);
    cmd.arg(path(log).parent().unwrap()).arg(path(folder)).arg(id);
    match bridge::ask(cmd, "order approvals", 10)? {
        Value::Null => Ok(None),
        Value::Text(reason) if matches!(reason.as_str(), "order" | "moved") => Ok(Some(reason)),
        _ => wrong("cannot check order approvals"),
    }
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
    fn team(&mut self, policy: &Value, id: &str, digest: &str, folders: &[String]) {
        self.why = Some("team");
        let read = || {
            let rule = load(&join(&self.folder, policy.text()?), folders).ok()?;
            let words =
                |key, sub| Some(rule.get(key)?.get(sub)?.list()?.iter().map(|one| limited(Some(one), 200)).collect::<Vec<_>>());
            let roles = words("authority", "spec_approval")?;
            let provider = field(&rule, "review_mode") == Some("repository");
            let people = if provider { words("repository_review", "allowed_reviewers")? } else { vec![] };
            Some((roles, people, provider))
        };
        let provider;
        (self.roles, self.people, provider) = read().unwrap_or_default();
        let role = self.roles.first().and_then(Option::as_deref).unwrap_or("ROLE");
        let mut words = vec![
            "bash".into(),
            join(&self.folder, ".agents/bootstrap.sh"),
            "workflow-approve".into(),
            format!("--feature-id={id}"),
            "--reviewer=NAME".into(),
            format!("--role={role}"),
            "--evidence-ref=WHERE".into(),
            format!("--spec-digest={digest}"),
        ];
        if provider {
            words.push("--pull-request=NUMBER".into());
        }
        self.command = words.iter().map(|s| shown(s)).collect::<Option<Vec<_>>>().map(|v| v.join(" "));
    }

    fn state(&mut self, raw: &Raw, item: &Feature, folders: &[String], snapshot: &Snapshot) -> Found<()> {
        self.why = Some("list");
        let folder = &item.worktree;
        let list = load(&join(folder, FEATURE_LIST), folders)?;
        let entry = entry(&list, item.id.as_deref())?;
        let (id, name) = (field(entry, "id").unwrap(), field(entry, "name").unwrap());
        self.status = limited(entry.get("status"), 50);
        self.hook = hook(entry);
        // The ledger still matters when the page for sending orders is disabled.
        self.order = order(raw, folder, id)?;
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
        if let Some(policy) = policy {
            self.team(policy, id, digest, folders);
        } else if read_bytes(&join(folder, ".agents/lib/workflow_cli.py"), TEXT, folders)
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
        let decided = row.can.is_some() || row.command.is_some();
        if !snapshot.unchanged() || marks() != before || (decided && !still_selected()) {
            return Decision { why: Some("spec"), folder: row.folder, id: row.id, hidden: row.hidden, ..Decision::default() };
        }
        row.digest = Some(digest.clone());
        row.tasks = Some(tasks.clone());
    }
    row
}
