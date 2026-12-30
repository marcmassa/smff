//! `update-adopt` and `inventory-adopt`: an inventory for a project from before there were any. Only what is as SMFF published it counts as
//! of SMFF; of the rest nobody knows, so each one will be a conflict, and the person says.
use crate::data::*;
use std::fs;

use kernel::git_state::historical_versions;
use kernel::inventory::{LEGACY, declared};

/// `history`: the checkout whose Git knows the earlier versions of each file.
pub fn adopt(root: &Path, release: &Release, smff: &Path, history: bool) -> Found<Answer> {
    let is_new = || match Record::read(root, smff)? {
        Some(_) => refuse!("{INVENTORY} is there already: only a project without one is adopted"),
        None => journal::refuse_unfinished(root),
    };
    is_new()?;
    if !declared(smff)?.get("update_from").and_then(|from| from.get("legacy_adoption")).is_some_and(Value::is_true) {
        return wrong("this version of SMFF does not adopt a project without an inventory");
    }
    let (mut files, mut uncertain, mut matched, mut earlier, mut unread) = (Vec::new(), Vec::new(), 0, 0, false);
    for (name, entry) in &release.record.files {
        let State::File(now) = state(root, name)? else { continue };
        let is_same = entry.baseline.as_ref() == Some(&now);
        let is_known = is_same
            || history && {
                let all = historical_versions(smff, name);
                unread |= all.is_err();
                all.unwrap_or_default().iter().any(|(_, bytes)| sha256(bytes) == now)
            };
        match (entry.seed, is_same, is_known) {
            (true, ..) => {}
            (_, true, _) => matched += 1,
            (.., true) => earlier += 1,
            _ => uncertain.push(name.as_str()),
        }
        let (digest, owner) = (is_known.then_some(now), if entry.seed { "seed" } else { "framework" });
        let line = dict([("sha256", maybe(&digest)), ("ownership", text(owner))]);
        files.push((name.clone(), Value::Dict(line)));
    }
    if matched + earlier == 0 {
        return wrong("no file of this project is as SMFF published it: is SMFF installed here?");
    }
    let count = Value::Int;
    let counts =
        dict([("matched", count(matched)), ("earlier_release", count(earlier)), ("uncertain", count(uncertain.len() as i64))]);
    let mut adopted = dict([("compared_with", release.record.version.clone())]);
    adopted.extend(counts.clone());
    let mut document = members(&release.record.document);
    for (name, value) in [("files", Value::Dict(files)), ("framework_version", text(LEGACY)), ("adopted", Value::Dict(adopted))] {
        put(&mut document, name, value);
    }

    let folder = root.join(".harness");
    let made = fs::create_dir(&folder);
    let written = Turn::take(root).and_then(|_turn| is_new().and_then(|()| write::json(root, INVENTORY, Value::Dict(document))));
    if let Err(error) = written {
        // Only an empty one goes.
        let _ = made.map(|()| fs::remove_dir(&folder));
        return Err(error);
    }
    let mut said = dict([("created", text(INVENTORY)), ("framework_version", text(LEGACY))]);
    said.extend(counts);
    let mut notes = Vec::new();
    if unread {
        notes.push("the history of the SMFF checkout cannot be read, so an earlier version of a file counts as changed".into());
    }
    if !uncertain.is_empty() {
        notes.push(format!(
            "nobody knows whether these were changed here: {}. No update touches them until you say, for each one, update-accept \
             or update-keep",
            uncertain.join(", ")
        ));
    }
    Ok(said_with(said, notes))
}
