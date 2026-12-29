//! Feature proofs in workflow state. Flow supplies the full-run requirement and holds the lock for writes.
use std::collections::BTreeSet;
use std::path::Path;
use std::sync::mpsc;
use std::time::Duration;

use crate::Judge;
use crate::{
    code::*,
    runs::{places::*, runs},
};
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::json::Value::*;
use base::text::squeezed;
use kernel::{optional, python::str_of};

#[path = "records.rs"]
mod records;
use Verdict::*;
pub use records::*;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Decision {
    Approved,
    ChangesRequested,
    Waived,
}

pub struct Review<'a> {
    pub decision: &'a str,
    pub reviewer: &'a str,
    pub evidence_ref: &'a str,
    pub reason: Option<&'a str>,
    pub named: Option<&'a str>,
    pub only_records: bool,
}

/// Flow writes the Closed value unchanged. Missing never carries a closing record.
#[derive(Debug)]
pub enum Verdict {
    Missing(Vec<String>),
    Closed(Value),
}

const WORKFLOW: &str = "./.agents/bootstrap.sh workflow-";
const HUMAN: &str = "--reviewer \"<who>\" --evidence-ref \"<where they said it>\"";

fn word<'a>(v: &'a Value, key: &str) -> Option<&'a str> {
    v.get(key).and_then(Value::text)
}

fn field<'a>(v: &'a Value, key: &str) -> &'a str {
    word(v, key).unwrap_or_default()
}

fn texts(values: Vec<String>) -> Value {
    List(values.into_iter().map(Text).collect())
}

fn object<const N: usize>(items: [(&str, Value); N]) -> Value {
    Dict(items.into_iter().map(|(k, v)| (k.into(), v)).collect())
}

fn set(value: &mut Value, key: &str, new: Value) {
    let Dict(items) = value else { unreachable!() };
    if let Some((_, v)) = items.iter_mut().find(|p| p.0 == key) {
        *v = new;
    } else {
        items.push((key.into(), new));
    }
}

// A fetched main can include omissions which the local tip has never seen.
fn target<'a>(root: &Path, mains: &'a Tips, all: &Omissions) -> Found<Option<&'a (String, String)>> {
    for tip in mains {
        if all.covered(root, &tip.1)? {
            return Ok(Some(tip));
        }
    }
    Ok(None)
}

fn accept(root: &Path, all: &Omissions, id: &str) -> Found<String> {
    let (line, mains) = main(root)?;
    if mains.iter().any(|p| p.1 == id) && all.covered(root, id)? {
        return Ok(line);
    }
    let Some((name, tip)) = target(root, &mains, all)? else {
        return wrong(format!("bring both tips of {line} together before reviewing the omitted merges"));
    };
    let pull = if name != &line && mains[0].0 == line && kernel::git_state::is_ancestor(root, &mains[0].1, tip)? {
        format!(" Run `git switch {} && git pull --ff-only` first or review the fetched tip.", said_as(&line, id))
    } else {
        String::new()
    };
    wrong(format!(
        "review a main tip containing all the merges that left files out: use --revision {}.{pull}",
        said_as(name, tip)
    ))
}

fn unmerged(j: &Judge, line: &str, branch: Option<&str>, id: &str, command: &str) -> Found<String> {
    let what = match branch {
        Some(b) if exists(j.root(), b)? => said_as(b, id),
        _ => id.into(),
    };
    let merge = if optional::installed(j.home(), "factory")? {
        format!("./.agents/bootstrap.sh integrate {what}")
    } else {
        format!("git switch {line} && git merge --no-ff {what}")
    };
    Ok(format!(
        "{line} has not received {what} as it was reviewed. If it is not merged: `{merge}`; if a server merged it: `git fetch`. If it is merged with something more, or with a conflict solved by hand, have {line} reviewed (git show --remerge-diff <merge>) and record it: {command}"
    ))
}

fn passes(j: &Judge, got: Option<&Receipt>, commit: Option<&str>, full: bool) -> Found<Value> {
    let mut kept = runs(j)?;
    kept.retain(|_, r| !full || r.full == Some(true));
    if kept.is_empty() {
        return Ok(Null);
    }
    let commits = match got {
        Some(receipt) => line_from(j.root(), receipt)?.into_iter().map(Some).collect(),
        None => vec![commit.map(String::from)],
    };
    for id in commits {
        if let Some(run) = kept.remove(&code(j.root(), id.as_deref())?) {
            return Ok(object([
                ("commit", id.map_or(Null, Text)),
                ("at", run.at.map_or(Null, Text)),
                ("full", run.full.map_or(Null, Bool)),
            ]));
        }
    }
    Ok(Null)
}

fn unrun(root: &Path, got: Option<&Receipt>, work: Option<&str>, full: bool) -> Found<String> {
    let mut there = String::new();
    let at = if let Some(r) = got {
        let line = main_line(root)?;
        there = format!("git switch {} && ", said_as(&line, &r.commit));
        if r.into != line {
            there.push_str("git pull --ff-only && ");
        }
        line
    } else if let Some(name) = work {
        format!("the code of {}", listed(&[name.into()], 1)?)
    } else {
        "the files that are here".into()
    };
    let flag = if full { " --full" } else { "" };
    Ok(format!("no whole run of the checks passed on {at}: `{there}./check.sh{flag} --quiet`"))
}

fn off(asked: &Settings) -> Vec<String> {
    GATES
        .into_iter()
        .zip([asked.approval, asked.checks, asked.merged, asked.review])
        .filter_map(|(name, on)| (!on).then_some(name.into()))
        .collect()
}

fn checks(root: &Path) -> Found<(i64, Vec<Value>)> {
    let manifest = optional::manifest(root)?;
    let mut count = 0;
    let mut ids = vec![];
    for c in manifest.get("quality_checks").and_then(Value::list).unwrap_or_default() {
        if c.dict().is_some() {
            count += 1;
            if c.get("required") == Some(&Bool(false)) {
                ids.push(c.get("id").unwrap_or(&Null).clone());
            }
        }
    }
    Ok((count, ids))
}

fn omission(missing: &mut Vec<String>, lost: Lost, command: &str) -> Found<()> {
    let mut why = lost.why.unwrap_or_default();
    if !lost.files.is_empty() {
        why = format!("Files left out ({}). {why}", listed(&lost.files, lost.files.len())?);
    }
    if !why.is_empty() {
        missing.push(format!("{} If intended, review the main line: {command}", why.trim_end()));
    }
    Ok(())
}

fn left_out(review: &Value) -> BTreeSet<&str> {
    review.get("left_out").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text).collect()
}

pub fn judge(j: &Judge, f: &Value, full: bool, named: Option<&str>) -> Found<Verdict> {
    let root = j.root();
    let asked = settings(root)?;
    let proof = required(root, f)?.value;
    let since = word(&proof, "since");
    let git = shared(root)?.is_some();
    let name = field(f, "name");
    let record = format!("`{WORKFLOW}review --feature-id {} --decision approved {HUMAN}`", field(f, "id"));
    let mut missing = vec![];
    let last = proof.get("review").filter(|r| r.is_true() && (!git || !field(r, "revision").is_empty()));
    // Turning off mandatory review does not discard an explicit acceptance
    // of omissions on main. A request for changes never grants it.
    let told = left_out(last.unwrap_or(&Null));
    let main_review =
        git && asked.merged && last.is_some() && last.and_then(|r| word(r, "branch")) == Some(main_line(root)?.as_str());
    let acceptance = if let Some(r) = last
        && main_review
        && !told.is_empty()
        && matches!(field(r, "decision"), "approved" | "waived")
    {
        word(r, "revision")
    } else {
        None
    };
    let mut reviewed = last.filter(|_| asked.review || acceptance.is_some() && named.is_none());
    if asked.review && reviewed.is_none() {
        missing.push(format!("nobody has reviewed it: give it to somebody who did not build it, and record what they say: {record}. Only the owner can waive it, with --decision waived and --reason"));
    } else if let Some(r) = reviewed
        && field(r, "decision") == "changes_requested"
    {
        let evidence = listed(&[str_of(r.get("evidence_ref").unwrap_or(&Null))], 1)?;
        missing.push(format!(
            "its last review asked for changes ({evidence}): commit them, have them reviewed and record it: {record}"
        ));
    }

    let mut selected;
    let (branch, commit, got, behind) = loop {
        let (branch, id) = if let Some(r) = reviewed.filter(|_| git) {
            (word(r, "branch"), field(r, "revision"))
        } else if git && (asked.checks || asked.merged) {
            selected = select(root, name, named)?;
            match &selected {
                Work::Selected(branch, id) => (branch.as_deref(), id.as_str()),
                Work::Missing(why) => {
                    missing.push(why.clone());
                    return Ok(Missing(missing));
                }
            }
        } else {
            break (None, None, None, Behind::Outside);
        };
        if !exists(root, id)? {
            if !asked.review && reviewed.take().is_some() {
                continue;
            }
            missing.push(absent(id));
            return Ok(Missing(missing));
        }
        let got = if asked.merged { received(root, id)? } else { None };
        let behind = if reviewed.is_none() || main_review || asked.merged && !told.is_empty() {
            let before = last.filter(|_| main_review).unwrap_or(&Null);
            inspect(root, name, id, word(before, "branch"), word(before, "revision"), since)?
        } else {
            Behind::Outside
        };
        // With review off, a notice about the topic must not select main.
        if !asked.review && reviewed.is_some() && !matches!(&behind, Behind::Main(all, _) if !all.files.is_empty()) {
            reviewed = None;
            continue;
        }
        break (branch, Some(id), got, behind);
    };
    if let Some(id) = commit {
        let mut left = Omissions::default();
        match behind {
            Behind::Unmerged(why) => {
                missing.push(why);
                return Ok(Missing(missing));
            }
            Behind::Main(all, _) => {
                // Committing the review itself can advance main.
                if let Some(seen) = acceptance
                    && !all.files.is_empty()
                    && (seen == id || exists(root, seen)? && kernel::git_state::is_ancestor(root, seen, id)?)
                    && all.covered(root, seen)?
                    && all.files.iter().all(|path| told.contains(path.as_str()))
                {
                    reviewed = last;
                } else {
                    left = all;
                }
            }
            Behind::Outside => {}
        }
        if asked.merged {
            let home = format!("feat/{name}");
            if left.why.is_none() && left.files.is_empty() {
                let branch_name = said_as(branch.unwrap_or(&home), &said_as(&home, id));
                collect(root, id, branch.unwrap_or(id), &branch_name, since, &mut left)?;
            }
            let (line, mains) = main(root)?;
            let command = match target(root, &mains, &left)? {
                Some((name, tip)) => format!("{} --revision {}`", record.trim_end_matches('`'), said_as(name, tip)),
                None => format!("bring both tips of {line} together before reviewing the omitted merges"),
            };
            if got.is_none() {
                missing.push(unmerged(j, &said_as(&line, id), branch, id, &command)?);
            }
            omission(&mut missing, left.report(), &command)?;
        }
        if let Some(r) = reviewed {
            let seen = field(r, "revision");
            if let Some(digest) = word(r, "code")
                && digest != code(root, Some(seen))?
            {
                missing.push(format!("the reviewed code does not match {seen}: have it reviewed again, and record it: {record}"));
            }
            for one in unseen(root, id, branch)? {
                missing.push(format!("{one}. Have it reviewed, once it is committed, and record it: {record}"));
            }
        }
    } else if let Some(r) = reviewed
        && field(r, "code") != code(root, None)?
    {
        missing.push(format!("the files are not those that were reviewed: have them reviewed again, and record it: {record}"));
    }
    let run = if asked.checks && (commit.is_some() || !git) {
        let run = passes(j, got.as_ref(), commit, full)?;
        if run == Null {
            missing.push(unrun(root, got.as_ref(), branch.or(commit), full)?);
        }
        run
    } else {
        Null
    };
    if !missing.is_empty() {
        return Ok(Missing(missing));
    }
    let (count, optional) = checks(root)?;
    let other = if git {
        let names = elsewhere(root)?.join("; ");
        Text(if names.is_empty() { "nothing".into() } else { names })
    } else {
        Null
    };
    let merged = got.map_or(Null, |r| {
        object([("commit", Text(r.commit)), ("into", Text(r.into)), ("commits_after_it", Int(r.commits_after_it as i64))])
    });
    Ok(Closed(object([
        ("off", texts(off(&asked))),
        ("merged", merged),
        ("checks", run),
        ("not_in_the_main_line", other),
        ("project_checks", Int(count)),
        ("not_required", List(optional)),
    ])))
}

pub fn exceptions(j: &Judge, features: &[Value]) -> Found<String> {
    let asked = settings(j.root())?;
    let (mut lost, mut waived, mut active) = (vec![], vec![], vec![]);
    for f in features.iter().filter(|f| field(f, "status") == "done" && marked(f)) {
        let proof = read(j, f)?;
        let id = field(f, "id");
        if proof.get("closed").and_then(Value::dict).is_none() {
            lost.push(format!("{id} is done, and {} does not say what closed it: restore that file from Git, or reopen it with `{WORKFLOW}transition --feature-id {id} --target in_progress --reason \"<why>\"` and finish it with /done", place(f)));
        } else if proof.get("review").and_then(|r| word(r, "decision")) == Some("waived") {
            waived.push(id.into());
        }
    }
    if !lost.is_empty() {
        return wrong(lost.join("; "));
    }
    for f in features {
        if field(f, "status") == "in_progress" && !noted(j, f)? {
            active.push(field(f, "id").into());
        }
    }
    let mut out = vec![];
    for (label, names) in [
        ("closed with a waived review", waived),
        ("in progress without a noted start", active),
        ("gates that are off", off(&asked)),
        ("checks that are not required", checks(j.root())?.1.iter().map(str_of).collect()),
    ] {
        if !names.is_empty() {
            out.push(format!("{label}: {}", listed(&names, names.len())?));
        }
    }
    Ok(out.join("; "))
}

pub fn to_finish(j: &Judge, f: &Value, building: bool, ticked: bool, full: bool) -> Found<String> {
    let command = |op| format!("`{WORKFLOW}{op} --feature-id {} --target done`", field(f, "id"));
    let transition = command("transition");
    let (j, f) = (j.clone(), f.clone());
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        let result = if building {
            required(j.root(), &f).map(|_| String::new())
        } else {
            judge(&j, &f, full, None).map(|v| match v {
                Missing(lacks) => {
                    lacks.iter().map(|s| s.split(": ").next().unwrap().split(". ").next().unwrap()).collect::<Vec<_>>().join("; ")
                }
                Closed(_) => format!("only {}{transition}", if ticked { "" } else { "its last tasks, and then " }),
            })
        };
        let _ = tx.send(result.unwrap_or_else(|e| squeezed(e.said())));
    });
    Ok(rx.recv_timeout(Duration::from_secs(1)).unwrap_or_else(|_| {
        format!("{} says it{}", command("validate"), if ticked { "" } else { ", once every task is ticked" })
    }))
}
