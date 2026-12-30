//! A project as every command here reads it: its list of features, its manifest and the folder of a spec. What is not there is None;
//! what is there and cannot be read or is cut is an error that names it. No link is followed out of the project.
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::{LIST, MANIFEST, is_folder, join, read_bytes, real};
use base::json::{Value, parse_bytes};
use base::text::{cut, decoded, from_os, path, squeezed};
use kernel::approval::{spec_digest, task_structure_digest};
use kernel::python::str_of;
use kernel::spec_paths::{SPEC_BASES, find_spec_dir};
use kernel::workflow_store::FEATURE_LIST;

pub struct Project {
    root: PathBuf,
    folders: [String; 1],
}

impl Project {
    pub fn at(root: &str) -> Found<Self> {
        let whole = real(root);
        if !is_folder(&whole)? {
            return wrong(format!("{root} is not a folder"));
        }
        Ok(Self { root: path(&whole), folders: [whole] })
    }

    pub fn root(&self) -> &Path {
        &self.root
    }

    pub fn bytes(&self, relative: &str) -> Found<Option<Vec<u8>>> {
        match read_bytes(&join(&self.folders[0], relative), LIST, &self.folders) {
            Ok(bytes) => Ok(Some(bytes)),
            Err(Trouble::Missing(_)) => Ok(None),
            Err(why) => wrong(format!("{relative} cannot be read: {why}")),
        }
    }

    pub fn text(&self, relative: &str) -> Found<Option<String>> {
        Ok(self.bytes(relative)?.map(|bytes| decoded(&bytes).into_owned()))
    }

    fn object(&self, relative: &str) -> Found<Option<Value>> {
        match self.bytes(relative)?.map(|bytes| parse_bytes(&bytes)) {
            None => Ok(None),
            Some(Some(found @ Value::Dict(_))) => Ok(Some(found)),
            Some(Some(_)) => wrong(format!("{relative} is not a JSON object: correct it, or restore it from Git")),
            Some(None) => wrong(format!("{relative} is not valid JSON: correct it, or restore it from Git")),
        }
    }

    pub fn manifest(&self) -> Found<Option<Value>> {
        self.object(MANIFEST)
    }

    /// None without a list. An entry that is no feature is an error: to leave it out would hide work.
    pub fn features(&self) -> Found<Option<Vec<Value>>> {
        let Some(mut data) = self.object(FEATURE_LIST)? else { return Ok(None) };
        let list = match &mut data {
            Value::Dict(items) => {
                items.iter_mut().find(|(name, _)| name == "features").map(|(_, value)| std::mem::replace(value, Value::Null))
            }
            _ => None,
        };
        let Some(Value::List(features)) = list else { return wrong(format!("{FEATURE_LIST} has no features array")) };
        match features.iter().position(|one| one.dict().is_none()) {
            Some(at) => wrong(format!("{FEATURE_LIST}: entry {} of features is not an object", at + 1)),
            None => Ok(Some(features)),
        }
    }

    /// The feature with that id or, if none has it, with that name; without one, the only one at work. Never a choice among several.
    pub fn feature(&self, asked: Option<&str>) -> Found<Value> {
        let Some(features) = self.features()? else { return wrong(format!("{FEATURE_LIST} not found")) };
        let with = |key: &str, said: &str| -> Vec<&Value> {
            features.iter().filter(|feature| feature.get(key).and_then(Value::text) == Some(said)).collect()
        };
        let found = match asked {
            None => with("status", "in_progress"),
            Some(asked) => Some(with("id", asked)).filter(|found| !found.is_empty()).unwrap_or_else(|| with("name", asked)),
        };
        match (found.as_slice(), asked) {
            ([one], _) => Ok((*one).clone()),
            ([], Some(asked)) => wrong(format!("no feature {asked} in {FEATURE_LIST}")),
            (_, Some(asked)) => {
                wrong(format!("{} features are {asked} in {FEATURE_LIST}: pass an id that only one has", found.len()))
            }
            (_, None) => wrong(format!("{} features are in_progress: pass --feature-id", found.len())),
        }
    }

    /// The same to build it, which a blocked one is not.
    pub fn to_build(&self, asked: Option<&str>) -> Found<Value> {
        let feature = self.feature(asked)?;
        if status(&feature) == "blocked" {
            return wrong(format!("{} is blocked: it is not built", field(&feature, "id")));
        }
        Ok(feature)
    }

    /// Refuses to build what nobody approved, or what is not the text that was approved.
    pub fn approved(&self, feature: &Value) -> Found<()> {
        if feature.get("sdd") != Some(&Value::Bool(false)) && matches!(status(feature), "pending" | "spec_ready") {
            return wrong(format!(
                "{} is {}: nobody approved its spec, so it is not built. A person reads it and approves it (/approve); one without \
                 a spec needs it first (/spec)",
                field(feature, "id"),
                status(feature)
            ));
        }
        match self.changed(feature, &self.spec_with_tasks(feature)?)? {
            Some(why) => wrong(why),
            None => Ok(()),
        }
    }

    /// What changed in a spec after its approval, and what to do. The marks of the tasks are free. An approval of before the digests
    /// does not say its text.
    pub fn changed(&self, feature: &Value, folder: &str) -> Found<Option<String>> {
        let Some(approval) = feature.get("spec_approval").filter(|_| feature.get("sdd") != Some(&Value::Bool(false))) else {
            return Ok(None);
        };
        let read = |name: &str| Ok::<_, Trouble>(self.bytes(&format!("{folder}/{name}"))?.unwrap_or_default());
        let differs = |key: &str, now: String| approval.get(key).is_some_and(|said| said.text() != Some(&now));
        let what = if differs("spec_digest", spec_digest(&read("requirements.md")?, &read("design.md")?)) {
            "requirements.md or design.md changed"
        } else if differs("task_digest", task_structure_digest(&read("tasks.md")?)) {
            "tasks.md changed beyond its marks"
        } else {
            return Ok(None);
        };
        let id = field(feature, "id");
        Ok(Some(format!(
            "{id}: {what} after the approval of {folder}/: put the approved text back, or a person approves the new one (workflow-approve)"
        )))
    }

    /// The folder of the spec of a feature, from the root. With `marker`, only one that has that file.
    pub fn spec(&self, feature: &Value, marker: Option<&str>) -> Found<Option<String>> {
        let found = find_spec_dir(&self.root, feature, &SPEC_BASES, marker)?;
        Ok(found.map(|found| from_os(found.strip_prefix(&self.root).unwrap_or(&found).as_os_str())))
    }

    /// The same for who cannot go on without its tasks.
    pub fn spec_with_tasks(&self, feature: &Value) -> Found<String> {
        match self.spec(feature, Some("tasks.md"))? {
            Some(found) => Ok(found),
            None => wrong(format!("{} has no tasks.md under {}", label(feature), SPEC_BASES.join(" or "))),
        }
    }
}

/// The files of steering that the manifest names.
pub fn steering(manifest: &Value) -> Vec<String> {
    let items = manifest.get("steering").and_then(Value::list).unwrap_or_default();
    items.iter().filter_map(|item| item.get("file").filter(|file| file.is_true()).map(str_of)).collect()
}

/// A field of a feature for a person: `?` when it is not there.
pub fn field(feature: &Value, name: &str) -> String {
    feature.get(name).map_or("?".into(), str_of)
}

pub fn label(feature: &Value) -> String {
    format!("{} {}", field(feature, "id"), field(feature, "name"))
}

pub fn status(feature: &Value) -> &str {
    feature.get("status").and_then(Value::text).unwrap_or("without a status")
}

/// One line of at most so many characters.
pub fn short(text: &str, limit: usize) -> String {
    let text = squeezed(text);
    if cut(&text, limit).len() == text.len() { text } else { format!("{}…", cut(&text, limit - 1).trim_end()) }
}
