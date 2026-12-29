//! Version one of progress/proofs. Flow holds the workflow lock across the read and the write.
use super::*;
use base::files::LIST;
use base::json::parse;
use kernel::git_state::{is_ancestor, moment};
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::render_json;
use std::time::{SystemTime, UNIX_EPOCH};

const ASSURANCE: &str = "declared-not-authenticated";

pub(super) fn marked(f: &Value) -> bool {
    f.get("proofs").is_some_and(Value::is_true)
}

pub(super) fn place(f: &Value) -> String {
    format!("progress/proofs/{}.json", field(f, "name"))
}

fn choice(word: &str) -> Option<Decision> {
    Some(match word {
        "approved" => Decision::Approved,
        "changes_requested" => Decision::ChangesRequested,
        "waived" => Decision::Waived,
        _ => return None,
    })
}

pub(super) struct Record {
    name: Name,
    original: Option<String>,
    pub value: Value,
}

impl Record {
    fn read(root: &Path, f: &Value) -> Found<Self> {
        let id = field(f, "id");
        let file = place(f);
        let name = Name::new(&file)?;
        let original = safe_fs::read_text(root, &name).map_err(|e| Trouble::Other(format!("{file}: {e}")))?;
        let value = original.as_deref().and_then(parse).unwrap_or(Null);
        if let Some(other) = word(&value, "feature_id")
            && other != id
        {
            return wrong(format!(
                "{file} is of {other}, which has the same name: give {id} another name in feature_list.json, or delete that file if {other} is no more"
            ));
        }
        if original.is_some() {
            let valid = value.get("review").is_none_or(|r| {
                r.dict().is_some()
                    && (!r.is_true() || choice(field(r, "decision")).is_some())
                    && r.get("assurance").is_none_or(|a| a.text() == Some(ASSURANCE))
            });
            if !valid
                || value.get("format_version") != Some(&Int(1))
                || field(&value, "feature_id").is_empty()
                || !matches!(value.get("since"), Some(Null | Text(_)))
            {
                return wrong(format!(
                    "{file} is broken or of another version: restore it from Git, or delete it and note the start again with {}",
                    note(id)
                ));
            }
        }
        Ok(Self { name, original, value })
    }

    fn write(&self, root: &Path) -> Found<()> {
        let text = render_json(&self.value)?;
        if text.len() as u64 > LIST {
            return wrong(format!("{} is larger than {LIST} bytes", self.name.as_str()));
        }
        safe_fs::replace_if_unchanged(root, &self.name, self.original.as_deref(), &text)
    }
}

fn note(id: &str) -> String {
    format!("`{WORKFLOW}transition --feature-id {id} --target in_progress`")
}

pub(super) fn required(root: &Path, f: &Value) -> Found<Record> {
    let id = field(f, "id");
    let how = note(id);
    if !marked(f) {
        return wrong(format!("{id}: its start was not noted: note it with {how}"));
    }
    let record = Record::read(root, f)?;
    if record.original.is_none() {
        return wrong(format!("{id}: {} is lost: restore it from Git, or note it with {how}", place(f)));
    }
    Ok(record)
}

pub(super) fn read(j: &Judge, f: &Value) -> Found<Value> {
    if !marked(f) {
        return Ok(Null);
    }
    Ok(Record::read(j.root(), f)?.value)
}

pub fn noted(j: &Judge, f: &Value) -> Found<bool> {
    Ok(read(j, f)? != Null)
}

pub fn decision(j: &Judge, f: &Value) -> Found<Option<Decision>> {
    Ok(read(j, f)?.get("review").and_then(|r| choice(field(r, "decision"))))
}

pub fn check_start(j: &Judge, f: &Value, approval: Option<&Value>) -> Found<()> {
    let root = j.root();
    if settings(root)?.approval
        && f.get("sdd") != Some(&Bool(false))
        && approval.and_then(|a| a.get("reviewer")).filter(|v| v.is_true()).is_none_or(|v| squeezed(&str_of(v)).is_empty())
    {
        let id = field(f, "id");
        return wrong(format!(
            "nobody has approved the spec of {id}: when a person approves it, record it with `{WORKFLOW}approve --feature-id {id} {HUMAN}`"
        ));
    }
    if shared(root)?.is_some() {
        main_line(root)?;
    }
    Ok(())
}

fn began(root: &Path, name: &str) -> Found<Value> {
    if tips(root, None)?.is_empty() && !exists(root, "HEAD")? {
        return Ok(Null);
    }
    let commit = match select(root, name, None)? {
        Work::Selected(_, id) => id,
        Work::Missing(_) => {
            if !exists(root, "HEAD")? {
                return Ok(Null);
            }
            work(root, name, Some("HEAD"))?.1
        }
    };
    Ok(Text(left_at(root, &commit)?.unwrap_or(commit)))
}

pub fn start(j: &Judge, f: &Value) -> Found<i64> {
    let root = j.root();
    let mut record = Record::read(root, f)?;
    let again = matches!(field(f, "status"), "in_progress" | "blocked");
    if !again || !marked(f) || record.original.is_none() {
        let since = if again || shared(root)?.is_none() { Null } else { began(root, field(f, "name"))? };
        record.value = object([("format_version", Int(1)), ("feature_id", Text(field(f, "id").into())), ("since", since)]);
        record.write(root)?;
    }
    Ok(1)
}

pub fn close(j: &Judge, f: &Value, closed: &Value) -> Found<()> {
    let mut record = required(j.root(), f)?;
    set(&mut record.value, "closed", closed.clone());
    record.write(j.root())
}

fn compared(root: &Path, since: Option<&str>, commit: &str, only: bool, omission: bool) -> Found<()> {
    let line = main_line(root)?;
    let base = match left_at(root, commit)? {
        Some(id) => id,
        None => match since {
            Some(id) if exists(root, id)? => id.into(),
            _ if only => {
                return wrong(format!("nobody knows where this work left {line}: record the review without --only-records"));
            }
            _ => return Ok(()),
        },
    };
    let files = if is_ancestor(root, commit, &base)? { vec![] } else { changed(root, &base, commit)? };
    if only && !files.is_empty() {
        return wrong(format!(
            "this work changes code: {}. Have it reviewed, and record it without --only-records",
            listed(&files, 3)?
        ));
    }
    if !only && files.is_empty() && !omission {
        let other = elsewhere(root)?.join("; ");
        let other = if other.is_empty() { "no place that Git knows" } else { &other };
        return wrong(format!(
            "it has no other code than where it left {line}. If the work is in another place, name it with --revision <branch or commit>; there is work that {line} lacks in: {other}. If it changes only records, say it with --only-records"
        ));
    }
    Ok(())
}

fn statement(s: &Review<'_>) -> Found<Value> {
    if choice(s.decision).is_none() {
        return wrong("--decision is approved, changes_requested or waived");
    }
    let mut review = object([("decision", Text(s.decision.into()))]);
    let mut empty = Vec::new();
    for (name, value, why) in [
        ("reviewer", s.reviewer, "--reviewer, who reviewed it or waives it"),
        ("evidence_ref", s.evidence_ref, "--evidence-ref, where they said it"),
        ("reason", s.reason.unwrap_or(""), "--reason, why it is waived"),
    ] {
        let value = squeezed(value);
        if value.is_empty() && (name != "reason" || s.decision == "waived") {
            empty.push(why);
        }
        set(&mut review, name, Text(value));
    }
    if !empty.is_empty() {
        return wrong(format!("a review that is {} needs {}", s.decision, empty.join("; ")));
    }
    Ok(review)
}

pub fn review(j: &Judge, f: &Value, s: &Review<'_>) -> Found<Value> {
    let root = j.root();
    let mut proof = required(root, f)?;
    let git = shared(root)?.is_some();
    let merged = settings(root)?.merged;
    let mut review = statement(s)?;
    let mut result = object([("review", Text(s.decision.into()))]);
    let name = field(f, "name");
    let mut acceptance = None;
    let (branch, commit) = if git {
        let since = word(&proof.value, "since");
        let before = proof.value.get("review").unwrap_or(&Null);
        let (b, id) = work(root, name, s.named)?;
        let left = match inspect(root, name, &id, word(before, "branch"), word(before, "revision"), since)? {
            Behind::Unmerged(why) => return wrong(why),
            Behind::Main(mut all, topics) if merged => {
                // With the branch gone, unchanged paths from the last main
                // review are the only surviving account of those omissions.
                if topics.is_empty()
                    && word(before, "branch") == Some(main_line(root)?.as_str())
                    && let Some(old) = word(before, "revision")
                    && (old == id || exists(root, old)? && is_ancestor(root, old, &id)?)
                {
                    let mut paths = left_out(before);
                    if old != id && !paths.is_empty() {
                        for path in changed(root, old, &id)? {
                            paths.remove(path.as_str());
                        }
                    }
                    all.files.extend(paths.into_iter().map(str::to_owned));
                }
                if !all.files.is_empty() {
                    acceptance = Some(accept(root, &all, &id)?);
                }
                topic_notices(root, &topics, since, &mut all.files)?;
                all.files.into_iter().collect::<Vec<_>>()
            }
            _ => vec![],
        };
        let waiting = uncommitted(root, &id, acceptance.as_deref().or(b.as_deref()))?;
        if !waiting.is_empty() {
            return wrong(format!("{}. Commit it, and repeat this", waiting.join("; ")));
        }
        compared(root, since, &id, s.only_records, acceptance.is_some())?;
        if !left.is_empty() {
            let paths = texts(left);
            set(&mut review, "left_out", paths.clone());
            set(&mut result, "left_out", paths);
        }
        (b, Some(id))
    } else if s.named.is_some_and(|s| !s.is_empty()) || s.only_records {
        return wrong("without Git the review is of the files that are here: record it without --revision and --only-records");
    } else {
        (None, None)
    };
    let digest = code(root, commit.as_deref())?;
    if let Some(id) = &commit
        && work(root, name, s.named)? != (branch.clone(), id.clone())
    {
        return wrong("the branch moved during review: have it reviewed again");
    }
    let branch = acceptance.or(branch);
    for value in [&mut review, &mut result] {
        set(value, "branch", branch.clone().map_or(Null, Text));
        set(value, "revision", commit.clone().map_or(Null, Text));
    }
    set(&mut review, "code", Text(digest));
    set(&mut review, "only_records", Bool(s.only_records));
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|e| Trouble::Other(e.to_string()))?;
    set(&mut review, "at", Text(moment(now.as_secs() as i64)));
    set(&mut review, "assurance", Text(ASSURANCE.into()));
    set(&mut result, "assurance", Text(ASSURANCE.into()));
    set(&mut proof.value, "review", review);
    if let Dict(items) = &mut proof.value {
        items.retain(|(k, _)| k != "closed");
    }
    proof.write(root)?;
    Ok(result)
}
