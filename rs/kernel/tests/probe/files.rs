//! Phase 3: `safe_fs`, `workflow_store`, `approval` and `spec_text`; and `python`, which is common.
use std::time::Duration;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::from_os;
use kernel::python::{self, Broken};
use kernel::safe_fs::{self, Kind};
use kernel::{approval, spec_text, workflow_store};

use crate::ask::{Ask, Give, bytes};

pub fn answer(name: &str, ask: &Ask) -> Option<Found<Value>> {
    let (module, function) = name.split_once('.')?;
    match module {
        "safe_fs" => files(function, ask),
        "workflow_store" => store(function, ask),
        "approval" | "spec_text" => specs(function, ask),
        "python" => words(function, ask),
        _ => return None,
    }
    .transpose()
}

fn files(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let (root, name) = (ask.root()?, ask.name()?);
    Ok(Some(match function {
        "read" => {
            // Python takes a signed length. It checks the length only after opening a regular file.
            let size = ask.maybe("limit").map(|_| ask.number("limit")).transpose()?.unwrap_or(-1);
            let limit = (size != -1).then_some(size.max(0) as u64);
            let read = if ask.maybe("start").is_some() { safe_fs::read_start } else { safe_fs::read };
            match read(&root, &name, limit)? {
                Some(_) if size < -1 => return wrong("read length must be non-negative or -1"),
                Some(data) => bytes(&data),
                None => Value::Null,
            }
        }
        "read_text" => safe_fs::read_text(&root, &name)?.give(),
        "append" => safe_fs::append(&root, &name, ask.text("line")?)?.give(),
        "exists" => safe_fs::exists(&root, &name)?.give(),
        "replace" => safe_fs::replace(&root, &name, &ask.bytes("bytes")?)?.give(),
        "replace_if_unchanged" => {
            safe_fs::replace_if_unchanged(&root, &name, ask.maybe_text("expected"), ask.text("text")?)?.give()
        }
        "remove" => safe_fs::remove(&root, &name)?.give(),
        "remove_empty_parents" => safe_fs::remove_empty_parents(&root, &name)?.give(),
        "list" => {
            let kind = |kind| match kind {
                Kind::File => "file",
                Kind::Link => "symlink",
                Kind::Other => "other",
            };
            let found = safe_fs::list(&root, &name)?;
            found.into_iter().map(|(name, what)| (name, kind(what))).collect::<Vec<_>>().give()
        }
        "folder_of" => from_os(&safe_fs::folder_of(&root, &name, ask.is_true("create"))?.1).give(),
        "locked" => {
            let wait = Duration::from_millis(ask.number("wait")?.max(0) as u64);
            safe_fs::locked(&root, &name, wait, || hold(ask))?.give()
        }
        _ => return Ok(None),
    }))
}

/// Says `held` in a line of its own, and keeps the lock for `hold` milliseconds.
fn hold(ask: &Ask) -> Found<()> {
    println!("held");
    std::thread::sleep(Duration::from_millis(ask.number("hold")? as u64));
    Ok(())
}

fn store(function: &str, ask: &Ask) -> Found<Option<Value>> {
    Ok(Some(match function {
        "load_json" => workflow_store::load_json(&ask.path("path")?)?,
        "repository_path" => workflow_store::repository_path(&ask.root()?, ask.value("configured")?, ask.text("field")?)?.give(),
        "parse_json" => workflow_store::parse_json(ask.text("text")?, ask.text("label")?)?,
        "render_json" => workflow_store::render_json(ask.value("value")?)?.give(),
        "read_state_json" => match workflow_store::read_state_json(&ask.root()?, &ask.name()?)? {
            Some(pair) => pair.give(),
            None => (Value::Null, Value::Null).give(),
        },
        "write_state_json" => {
            let expected = ask.maybe_text("expected");
            workflow_store::write_state_json(&ask.root()?, &ask.name()?, expected, ask.value("value")?)?.give()
        }
        "refuse_incomplete" => workflow_store::refuse_incomplete(&ask.root()?)?.give(),
        "locked" => workflow_store::locked(&ask.root()?, || hold(ask))?.give(),
        _ => return Ok(None),
    }))
}

fn specs(function: &str, ask: &Ask) -> Found<Option<Value>> {
    Ok(Some(match function {
        "spec_digest" => approval::spec_digest(&ask.bytes("requirements")?, &ask.bytes("design")?).give(),
        "digest_from_spec_dir" => approval::digest_from_spec_dir(&ask.path("folder")?)?.give(),
        "task_structure_digest" => approval::task_structure_digest(&ask.bytes("tasks")?).give(),
        "validate_tasks" => spec_text::validate_tasks(ask.text("tasks")?)?.give(),
        _ => return Ok(None),
    }))
}

fn words(function: &str, ask: &Ask) -> Found<Option<Value>> {
    Ok(Some(match function {
        "repr" => python::repr(ask.value("value")?).give(),
        "read_text" => python::read_text(&ask.path("path")?)?.give(),
        "loads" => match python::loads(ask.text("text")?) {
            Ok(value) => value,
            Err(Broken::Said(why)) => return wrong(why),
            Err(Broken::Deep) => return wrong("RecursionError"),
        },
        _ => return Ok(None),
    }))
}
