//! What a person decides on a file that an update did not touch: keep theirs, or take that of SMFF. It is noted in the inventory, only for
//! the files that they name.

use crate::data::*;

use crate::apply::{Last, Work};
use crate::plan;
use crate::{begin, beside, modules, rendered};

/// The inventory with another line for these files, or none, and without their conflicts.
fn noted(document: &Value, lines: Vec<(&str, Option<Value>)>) -> Value {
    let mut document = members(document);
    if let Some(Value::Dict(files)) = member(&mut document, "files") {
        for (path, line) in &lines {
            match line {
                Some(line) => put(files, path, line.clone()),
                None => files.retain(|(name, _)| name != path),
            }
        }
    }
    if let Some(Value::List(all)) = member(&mut document, "conflicts") {
        all.retain(|one| lines.iter().all(|(path, _)| one.text() != Some(path)));
    }
    Value::Dict(document)
}

/// From here on they are of the project, and no update proposes them.
pub fn keep(root: &Path, smff: &Path, paths: &[&str]) -> Found<Answer> {
    let _turn = Turn::take(root)?;
    let document = plan::installed(root, smff)?.document;
    // Undoing it would bring back an inventory without this.
    journal::refuse_unfinished(root)?;
    let (mut lines, mut notes) = (Vec::new(), Vec::new());
    for path in paths {
        let known = document.get("files").and_then(|files| files.get(path)?.dict());
        let is_conflict = || document.get("conflicts")?.list()?.iter().find(|one| one.text() == Some(path));
        let mut line = match known {
            Some(line) => line.to_vec(),
            None if is_conflict().is_some() => dict([("sha256", Value::Null)]),
            None => return refuse!("{path} is not in the inventory, nor a conflict of the last update"),
        };
        put(&mut line, "ownership", text("seed"));
        lines.push((*path, Some(Value::Dict(line))));
        if there(root, path)?.is_none() {
            notes
                .push(format!("{path} is not here, and no update will bring it: copy it from the SMFF checkout if it is needed"));
        } else if begin::TOGETHER.contains(path) {
            notes.push(format!(
                "{path} runs the commands of the project: while it is yours, an update that changes it does not begin. To take \
                 that of SMFF: {}",
                order("update-accept", root, &[path])
            ));
        }
    }
    write::json(root, INVENTORY, noted(&document, lines))?;
    Ok(said_with(dict([("project_owned", list(paths.iter().copied()))]), notes))
}

/// Take the files of the release in place of these, with a copy. One of those that change together is only noted: `update-apply` changes
/// it with the rest. `current`: how the only one was when the person saw it.
pub fn accept(root: &Path, release: &Release, smff: &Path, paths: &[&str], current: Option<&str>) -> Found<Answer> {
    if current.is_some() && paths.len() != 1 {
        return wrong("--current is for one file");
    }
    let _turn = Turn::take(root)?;
    let _still = render::door::lock(root)?;
    let case = Case::read(root, release, smff)?;
    let plan = plan::plan(&case, None)?;
    let (mut now, mut later, mut lines) = (Vec::new(), Vec::new(), Vec::new());
    for path in paths {
        let is_ours = |one: &&Action| {
            one.act == Act::Conflict || one.act == Act::Keep && release.record.files.get(*path).is_some_and(|entry| !entry.seed)
        };
        let found = plan.actions.iter().find(|one| one.path == *path).filter(is_ours);
        let Some(one) = found else { return refuse!("{path} is not a conflict, nor a file of SMFF that was kept") };
        if one.new.is_none() {
            return refuse!(
                "this version has no {path} to put here. To leave yours: {}. If you do not want it, delete it",
                order("update-keep", root, &[path])
            );
        }
        if current.is_some_and(|said| said != one.current.as_deref().unwrap_or("absent")) {
            return Ok(Answer::Changed(format!("{path} is no longer as it was shown: nothing was changed. Look at it again")));
        }
        if let State::Blocked(why) = state(root, path)? {
            return refuse!("{path} cannot be replaced: {why}");
        }
        let mut line = release.record.document.get("files").and_then(|files| files.get(path)).cloned();
        if begin::changes(&case.installed, one) {
            later.push(*path);
            // Without a line, one that is not here is a new file.
            line = line.filter(|_| one.current.is_some());
            if let (Some(Value::Dict(line)), Some(current)) = (&mut line, &one.current) {
                put(line, "sha256", Value::Null);
                put(line, "accepted", text(current));
            }
        } else {
            now.extend(beside::action(root, one)?);
            now.push(Action { act: Act::Replace, ..one.clone() });
        }
        lines.push((*path, line));
    }
    let id = Value::List(vec![text(plan.digest()), list(paths.iter().copied())]).to_json();
    let work = Work {
        id: format!("accept-{}", &sha256(id.as_bytes())[..12]),
        from: plan.from.clone(),
        to: plan.to.clone(),
        release,
        actions: now.iter().collect(),
        conflicts: Vec::new(),
        inventory: noted(&case.installed.document, lines),
        modules: None,
        last: Last::Nothing,
    };
    let mut notes = beside::notes(&case, &plan, &now)?;
    let id = work.run(root, &Signals::listen()?)?.id;

    if !later.is_empty() {
        notes.push(format!(
            "not changed yet, nor copied: {}. The files that run the commands change together, with update-apply",
            later.join(", ")
        ));
        // It is done: what cannot be looked at now is said by update-plan.
        if let Ok(case) = Case::read(root, release, smff)
            && let Ok(plan) = plan::plan(&case, None)
        {
            notes.extend(beside::notes(&case, &plan, &plan.actions).unwrap_or_default());
            let set = begin::set(&case.installed, &plan).join(", ");
            notes.push(format!("they are {set}. Read their plan with update-plan: its digest is now {}", plan.digest()));
            let left = begin::together(&case, &plan).ok().flatten();
            notes.extend(left.map(|why| format!("update-apply will refuse this: {why}")));
        }
    }
    let changes = now.iter().map(|one| (one.path.as_str(), one.current.is_none()));
    notes.extend(rendered::stale(root, &release.catalogue, changes, "Run"));
    notes.extend(modules::lacking(root, &release.catalogue, paths)?);
    Ok(said_with(dict([("accepted", list(paths.iter().copied())), ("backup", text(format!("{BACKUPS}/{id}")))]), notes))
}
