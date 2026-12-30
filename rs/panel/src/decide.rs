//! What a person decides: to approve a spec, to begin its feature and to verify the main line. A person approves only the text that
//! this panel gave, by its digest, and what the command recorded is read in the list of the project, not in what it said.
use std::path::Path;

use super::{
    Answers,
    prepare::{Made, is_usable},
    text,
};
use crate::answers::tip::Tip;
use crate::clock::{day_of, now, written};
use crate::documents::{listed, spec};
use crate::files::{MANIFEST, join, load, plain_path, real};
use crate::json::{Value, parse};
use crate::open::{Open, fleet, open_in};
use crate::raw::Raw;
use crate::seal::{Seal, there};
use crate::sync::locked;
use crate::text::{from_os, path, visible};
use crate::turns::no;
use crate::values::dict;

/// What the page says when it showed both texts to the end.
const WHOLE: &str = "requirements,design";

/// Only letters and numbers, with one space between words and around them.
fn bare(line: &str) -> String {
    let plain: String = line.to_lowercase().chars().map(|one| if one.is_alphanumeric() { one } else { ' ' }).collect();
    format!(" {} ", plain.split_whitespace().collect::<Vec<_>>().join(" "))
}

/// How many questions a text leaves open, at least: the points of a section that is called so, or one for what it says in another way.
/// The page finds each one with its name; this is so that none of its answers can be missing.
fn asked(text: &str) -> usize {
    const TITLES: [&str; 4] = [" open question ", " open questions ", " pregunta abierta ", " preguntas abiertas "];
    const NOTHING: [&str; 7] = ["  ", " none ", " no ", " nothing ", " ninguna ", " no hay ", " nada "];
    let (mut depth, mut is_code, mut points, mut others, mut margin) = (0, false, 0, 0, None);
    for line in text.lines() {
        let (inner, said) = (line.trim_start(), bare(line));
        if inner.starts_with("```") || inner.starts_with("~~~") {
            is_code = !is_code;
        }
        let level = inner.chars().take_while(|one| *one == '#').count();
        let is_title = !is_code && (1..=6).contains(&level) && inner[level..].starts_with([' ', '\t']);
        if is_title && (depth == 0 || level <= depth) {
            depth = if TITLES.iter().any(|title| said.contains(title)) { level } else { 0 };
        } else if depth != 0 && !NOTHING.contains(&said.as_str()) {
            let digits = inner.trim_start_matches(|one: char| one.is_ascii_digit());
            let begins = |said: &str, marks: &[&str]| marks.iter().any(|mark| said.starts_with(mark));
            let is_point = begins(inner, &["- ", "* ", "+ "]) || digits.len() < inner.len() && begins(digits, &[". ", ") "]);
            let place = line.len() - inner.len();
            if is_point && !is_code && place <= *margin.get_or_insert(place) {
                // One that says that there is none asks nothing.
                points += usize::from(!NOTHING.contains(&bare(digits).as_str()));
            } else {
                others = 1;
            }
        }
    }
    points.max(others)
}

/// `Q1: ...` for each question of the page. `true` is what the design proposes. None: one has no answer.
fn answered(said: &str) -> Option<Vec<String>> {
    let said = parse(said)?;
    let one = |(name, answer): &(String, Value)| {
        let answer = match answer {
            Value::Bool(true) => "as proposed".into(),
            Value::Text(answer) => Some(answer.split_whitespace().collect::<Vec<_>>().join(" ")).filter(|one| !one.is_empty())?,
            _ => return None,
        };
        Some(format!("{name}: {answer}"))
    };
    said.dict()?.iter().map(one).collect()
}

fn refuse_open(root: &str, home: &str, stops: &[&str]) -> Result<(), Value> {
    open_in(root, fleet(Some(home))).iter().find(|one| stops.contains(&one.what)).map_or(Ok(()), |one| Err(no(one.what)))
}

impl Answers {
    pub(super) fn decided(&self, name: &str, request: &Value, build: &str) -> Result<Made, Value> {
        let get = |field| text(request, field).unwrap_or_default();
        let root = get("project");
        if name.starts_with("verify") {
            return self.verified(name, root, get("commit"), build);
        }
        let known = self.projects.known(root).ok_or_else(|| no("name"))?;
        if name == "answer" {
            return self.answered_to(root, get("report"), known.raw.log.as_deref(), build);
        }
        let item = known.raw.features.iter().find(|item| item.key == get("feature")).ok_or_else(|| no("name"))?;
        let is_approval = name == "approve";
        if is_approval {
            if !self.listed_spec(root, get("digest"), get("tasks")) {
                return Err(no("name"));
            }
            if !["read", "reviewer", "answers"].iter().all(|field| is_usable(get(field))) {
                return Err(no("value"));
            }
        }
        let reviewer = get("reviewer").split_whitespace().collect::<Vec<_>>().join(" ");
        if visible(&reviewer, false) != reviewer {
            return Err(no("sign"));
        }
        let answers = if is_approval { answered(get("answers")).ok_or_else(|| no("unanswered"))? } else { Vec::new() };
        // Without a spec there is nothing to look at but its state.
        let bare = || no(if item.status.as_deref() == Some("spec_ready") { "spec" } else { "stage" });
        let said = spec(&known.raw, &item.key).ok_or_else(bare)?;
        let now_is = &said.decision;
        let stands = now_is.approval.as_ref().is_some_and(|one| one.get("stands") == Some(&Value::Bool(true)));
        // What an order writes in the list, and what the person does, could not be told apart.
        let why = if now_is.order.as_deref() == Some("order") {
            Some("order")
        } else if let Some(why) = now_is.why.filter(|why| is_approval || !matches!(*why, "retired" | "old")) {
            Some(why)
        } else if now_is.status.as_deref() != Some("spec_ready") {
            Some("stage")
        } else if stands == is_approval {
            Some(if is_approval { "approved" } else { "unapproved" })
        } else if !is_approval {
            None
        } else if get("read") != WHOLE {
            Some("unread")
        } else if now_is.digest.as_deref() != Some(get("digest")) {
            Some("text")
        } else if said.texts[..2].iter().flatten().map(|text| asked(text)).max().unwrap_or(0) > answers.len() {
            Some("unanswered")
        } else {
            None
        };
        if let Some(why) = why {
            return Err(no(why));
        }
        refuse_open(root, build, &["unfinished", "unknown"])?;
        let (Some(id), Some(directory)) = (&item.id, item.spec_in.as_ref().zip(item.spec.as_ref())) else {
            return Err(no("list"));
        };
        let directory = join(directory.0, directory.1);
        let mut made = Made {
            folder: item.worktree.clone(),
            feature: Some(item.key.clone()),
            spec: Some((id.clone(), directory)),
            ..Made::default()
        };
        if !is_approval {
            made.words = vec!["workflow-transition".into(), format!("--feature-id={id}"), "--target=in_progress".into()];
            made.given = Some(dict!("folder" => &made.folder, "id" => id));
            return Ok(made);
        }
        let first = format!("panel, {}: requirements and design read to the end", written(day_of(now())));
        let evidence = std::iter::once(first).chain(answers).collect::<Vec<_>>().join("; ");
        let digest = get("digest");
        made.words = vec![
            "workflow-approve".into(),
            format!("--feature-id={id}"),
            format!("--reviewer={reviewer}"),
            format!("--evidence-ref={evidence}"),
            format!("--spec-digest={digest}"),
        ];
        made.tasks.clone_from(&now_is.tasks);
        if now_is.tasks.as_deref() != Some(get("tasks")) {
            made.open.push(Open { what: "tasks", who: None, since: None, why: None });
        }
        made.given = Some(dict!("folder" => &made.folder, "id" => id, "digest" => digest, "reviewer" => reviewer,
            "evidence" => evidence, "confirmed" => now_is.tasks.as_deref()));
        Ok(made)
    }

    /// The question of a report is answered once, and only while it is there.
    fn answered_to(&self, root: &str, id: &str, log: Option<&str>, build: &str) -> Result<Made, Value> {
        let report = {
            let held = locked(&self.reports);
            held.get(id).filter(|_| held.listed(root).iter().any(|one| one == id)).ok_or_else(|| no("name"))?
        };
        if there(&path(&crate::documents::sidecar(&report.path)))?.is_some() {
            return Err(no("answered"));
        }
        let place = path(&report.path);
        let number = place.file_stem().map(from_os).unwrap_or_default();
        if place.parent() != log.map(|log| path(log).join("reports")).as_deref()
            || !number.starts_with(|one: char| one.is_ascii_digit())
        {
            return Err(no("name"));
        }
        if !there(&place)?.is_some_and(|said| said.is_file()) {
            return Err(no("gone"));
        }
        let words = vec!["report".into(), format!("--answer={number}"), format!("--project={root}")];
        Ok(Made {
            folder: build.into(),
            words,
            feature: report.feature().map(String::from),
            report: Some(report.path),
            ..Made::default()
        })
    }

    fn verified(&self, name: &str, root: &str, commit: &str, build: &str) -> Result<Made, Value> {
        if self.listed_commit(root).flatten().as_deref() != Some(commit) {
            return Err(no("name"));
        }
        let is_again = name == "verify-again";
        crate::refs::forget(root);
        let tip = Tip::read(root, self.home.as_deref());
        let why = if tip.why.is_some() {
            tip.why
        } else if tip.commit.as_deref() != Some(commit) {
            Some("tip")
        } else if matches!(tip.state, Some("running" | "queued")) {
            Some("queued")
        } else if tip.result.is_some() != is_again {
            Some(if is_again { "unverified" } else { "verified" })
        } else {
            None
        };
        if let Some(why) = why {
            return Err(no(why));
        }
        refuse_open(root, build, if is_again { &["unfinished", "unknown", "verification"] } else { &["unfinished", "unknown"] })?;
        let mut made = Made { folder: root.into(), ..Made::default() };
        let words: &[&str] = if is_again { &["verify", "--fresh", commit] } else { &["verify", "--queue", "--start", commit] };
        made.words = words.iter().map(|word| word.to_string()).collect();
        if is_again {
            // Where the folder of the person leads is decided once: the seal and who writes use the same path.
            let log = tip.words.as_ref().and_then(|words| text(words, "verify-again")).ok_or_else(|| no("main"))?;
            let (cache, rest) = log.rsplit_once("/harness-verify/").ok_or_else(|| no("log"))?;
            made.log = Some(format!("{}/harness-verify/{rest}", real(cache)));
        }
        Ok(made)
    }

    /// What acts in a decision besides the programs of the folder where it runs.
    pub(super) fn decision_inputs(seal: &mut Seal, folder: &str, (id, directory): &(String, String)) -> Result<(), Value> {
        let here = path(folder);
        // Another feature of the list can change meanwhile, and this one not.
        seal.watch(&here.join("feature_list.json"))?;
        let entry = listed(folder, id).map_err(|_| no("list"))?;
        let name = text(&entry, "name").unwrap_or_default().to_string();
        seal.add(entry);
        for name in ["hooks", ".githooks"] {
            seal.include(&here.join(name))?;
        }
        let directory = path(directory);
        if directory.parent() != Some(&here.join("specs")) {
            return Err(no("name"));
        }
        seal.include(&directory)?;
        let manifest = load(&join(folder, MANIFEST), &[real(folder)]).map_err(|_| no("changed"))?;
        if let Some(policy) = manifest.get("team_policy").filter(|policy| policy.is_true()) {
            let policy = policy.text().filter(|policy| plain_path(policy)).ok_or_else(|| no("name"))?;
            seal.include(&here.join(policy))?;
            seal.include(&here.join(format!("progress/work/{name}.json")))?;
        }
        Ok(())
    }

    /// Whether the list says what was asked, whatever the command printed; None when it cannot be read. `tasks`: it is approved, with
    /// other tasks than those of the confirmation. Then the orders are told that it is of the person, and the name is kept.
    pub(super) fn recorded(raw: Option<&Raw>, name: &str, given: &Value) -> Value {
        let field = |name| text(given, name).unwrap_or_default();
        let Ok(entry) = listed(field("folder"), field("id")) else { return Value::Null };
        if name == "start" {
            return Value::Bool(text(&entry, "status") == Some("in_progress"));
        }
        let found = entry.get("spec_approval").cloned().unwrap_or(Value::Null);
        let is_same = |one, other| text(&found, one).is_some_and(|said| said == field(other));
        if !is_same("spec_digest", "digest") || !is_same("reviewer", "reviewer") {
            return Value::Bool(false);
        }
        // What cannot be told or kept is asked for again.
        if is_same("evidence_ref", "evidence")
            && let Some(common) = raw.and_then(|raw| raw.log.as_deref()).map(path).as_deref().and_then(Path::parent)
        {
            let _ = orders::left::trust(common, &path(field("folder")), &entry);
        }
        let _ = crate::list::sign(field("reviewer"));
        if is_same("task_digest", "confirmed") { Value::Bool(true) } else { Value::Text("tasks".into()) }
    }
}

/// The folder of a spec can be in another copy of the project, and only in one that both know.
pub(super) fn check_copy(seal: &mut Seal, root: &str, folder: &str, common: Option<&Path>) -> Result<(), Value> {
    seal.folder(folder)?;
    let is_copy = crate::refs::worktrees(root).is_ok_and(|all| all.iter().any(|one| one.there && one.path == folder));
    if !is_copy || common.is_none() || seal.repository(&path(folder), false)?.as_deref() != common {
        return Err(no("gone"));
    }
    Ok(())
}

#[cfg(test)]
#[path = "../tests/unit/decide.rs"]
mod tests;
