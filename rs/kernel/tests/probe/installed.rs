//! Phase 5: `inventory`, `pending` and `candidate`.
use std::path::PathBuf;

use base::error::Found;
use base::json::Value;
use kernel::{candidate, inventory, pending};

use crate::ask::{Ask, Give, bytes, dict};

pub fn answer(name: &str, ask: &Ask) -> Option<Found<Value>> {
    let (module, function) = name.split_once('.')?;
    match module {
        "inventory" => files(function, ask),
        "pending" => places(function, ask),
        "candidate" => commits(function, ask),
        _ => return None,
    }
    .transpose()
}

fn files(function: &str, ask: &Ask) -> Found<Option<Value>> {
    Ok(Some(match function {
        "declared" => inventory::declared(&ask.framework()?)?,
        "version_key" => inventory::version_key(ask.value("text")?)?.map(Value::from).give(),
        "require_format" => inventory::require_format(&ask.framework()?, ask.text("kind")?, ask.value("value")?)?,
        "check_manifest" => inventory::check_manifest(&ask.root()?, &ask.framework()?)?.give(),
        "plain_path" => inventory::plain_path(ask.value("relative")?)?.give(),
        "digest" => inventory::digest(&ask.path("path")?)?.give(),
        "payload" => inventory::payload(&ask.root()?)?.give(),
        "load" => inventory::load(&ask.root()?, &ask.framework()?)?.give(),
        "status" => {
            let found = inventory::status(&ask.root()?, &ask.framework()?)?;
            let files = |found: inventory::Status| {
                dict([
                    ("unchanged", found.unchanged.give()),
                    ("modified", found.modified.give()),
                    ("missing", found.missing.give()),
                    ("uncertain", found.uncertain.give()),
                ])
            };
            found.map(|(document, found)| (document, files(found))).give()
        }
        "describe" => inventory::describe(&ask.root()?, &ask.framework()?)?.give(),
        _ => return Ok(None),
    }))
}

fn places(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let all = |places: Vec<pending::Place>| -> Value {
        places.iter().map(|one| Value::List(vec![one.file.give(), one.line.give(), one.what.give()])).collect::<Vec<_>>().give()
    };
    Ok(Some(match function {
        "is_new" => pending::is_new(&ask.root()?, &ask.framework()?)?.give(),
        "marker" => pending::marker(ask.text("line")?).give(),
        "of_document" => pending::of_document(ask.text("text")?, ask.is_true("sectioned")).give(),
        "of_features" => pending::of_features(ask.text("text")?)?.give(),
        "pending" => all(pending::pending(&ask.root()?)?),
        "left" => {
            // rs_probe.ask calls its first argument "name".
            let file = ask.maybe_text("file").or_else(|| ask.maybe_text("name"));
            all(pending::left(&ask.root()?, &ask.framework()?, file)?)
        }
        _ => return Ok(None),
    }))
}

fn commits(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let label = |usual| ask.maybe_text("label").unwrap_or(usual);
    let place = || -> Found<(PathBuf, &str, &str)> { Ok((ask.root()?, ask.text("revision")?, ask.text("relative")?)) };
    Ok(Some(match function {
        "tree_entry" => {
            let (root, revision, relative) = place()?;
            candidate::tree_entry(&root, revision, relative)?.map(|found| vec![found.mode, found.kind, found.object]).give()
        }
        "optional_blob_at" => {
            let (root, revision, relative) = place()?;
            candidate::optional_blob_at(&root, revision, relative, label("file"))?.map(|said| bytes(&said)).give()
        }
        "regular_blob_at" => {
            let (root, revision, relative) = place()?;
            bytes(&candidate::regular_blob_at(&root, revision, relative, label("evidence source"))?)
        }
        "worktree_clean" => candidate::worktree_clean(&ask.root()?)?.give(),
        "paths_in_history" => {
            let found = candidate::paths_in_history(&ask.root()?, ask.text("folder")?)?;
            found.into_iter().collect::<Vec<_>>().give()
        }
        "only_state_paths" => candidate::only_state_paths(ask.texts("paths")?.iter().map(String::as_str)).give(),
        "merge_base" => candidate::merge_base(&ask.root()?, ask.text("first")?, ask.text("second")?)?.give(),
        "require_commit" => candidate::require_commit(&ask.root()?, ask.value("value")?, ask.text("field")?)?.give(),
        "require_ancestor" => {
            let (ancestor, descendant) = (ask.text("ancestor")?, ask.text("descendant")?);
            candidate::require_ancestor(&ask.root()?, ancestor, descendant, ask.text("field")?)?.give()
        }
        "candidate_paths_dirty" => candidate::candidate_paths_dirty(&ask.root()?)?.give(),
        "changed_paths" => candidate::changed_paths(&ask.root()?, ask.text("base")?, ask.text("candidate")?)?.give(),
        _ => return Ok(None),
    }))
}
