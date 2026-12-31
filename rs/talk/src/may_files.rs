//! Which files a talk reads and changes without asking: those of its folder, but what decides, proves or approves (R6).
//!
//! It gives why the person is asked, or None. What cannot be looked at is an error, and is asked too.
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path};

use base::chars::is_printable;
use base::error::Found;
use base::json::Value;
use base::text::{from_os, path};
use flow::named::{folded, place_of, to_git};
use held::copies::{resolved, there};
use held::left::{here, seen};
use held::record::of;
use kernel::spec_paths::{feature_for_dir, load_features};

const LIST: &str = "feature_list.json";
/// Names that ask at any depth: a copy of the project can be in its folder. Of Git is all that begins with `.git`.
const ASKED: [&str; 8] = [LIST, ".agents", ".claude", ".codex", ".husky", ".harness", ".mcp.json", "check.sh"];
const GIT: &str = "it is in the folder of Git, where the talks are too";
const OUT: &str = "it is out of the folder of the talk";
/// A CLI can take these otherwise than the system: it cuts spaces, knows `~`, and takes `..` away before it follows a link.
const UNSURE: &str = "its path can lead to another place than it seems";

type Why = Option<String>;

fn unsure(said: &str) -> bool {
    said.trim() != said
        || said.is_empty()
        || said.starts_with('~')
        || said.chars().any(|one| one != ' ' && !is_printable(one))
        || path(said).components().any(|part| part == Component::ParentDir)
}

/// The parts of a path from the folder; None when it is out of it. Each folder on its way is looked at, and not its name.
fn parts(place: &Path, root: &Path) -> Found<Option<Vec<String>>> {
    let Some(root) = there(root)? else { return Ok(None) };
    let mut found = Vec::new();
    for one in place.ancestors() {
        if there(one)?.is_some_and(|one| (one.dev(), one.ino()) == (root.dev(), root.ino())) {
            found.reverse();
            return Ok(Some(found));
        }
        found.extend(one.file_name().map(from_os));
    }
    Ok(None)
}

/// The parts of a path as it was given, and where it leads.
fn both(root: &Path, said: &str) -> Found<Option<[Vec<String>; 2]>> {
    let place = root.join(path(said));
    let Some(leads) = parts(&resolved(&place), root)? else { return Ok(None) };
    // By a link from out of the folder it is there all the same, but is not named by it.
    Ok(Some([parts(&place, root)?.unwrap_or_default(), leads]))
}

pub fn reads(root: &Path, tool: &str, input: &Value) -> Found<Why> {
    let name = if tool == "Read" { "file_path" } else { "path" };
    let mut asked: Vec<&str> = Vec::new();
    match of(input, name) {
        Value::Text(said) => asked.push(said),
        Value::Null if tool != "Read" => (),
        _ => return Ok(Some("what it reads is not said".into())),
    }
    let start;
    if tool == "Glob" {
        let Some(pattern) = of(input, "pattern").text() else { return Ok(Some("what it looks for is not said".into())) };
        if pattern.contains("..") || pattern.starts_with(['/', '~', '{']) {
            return Ok(Some(OUT.into()));
        }
        // What is before the first sign can be a link.
        let plain = pattern.split(['*', '?', '[', '{', '\\']).next().unwrap_or_default();
        start = format!("{}/{plain}", asked.first().unwrap_or(&"."));
        asked.push(&start);
    }
    if let Some(glob) = of(input, if tool == "Glob" { "pattern" } else { "glob" }).text() {
        let top = asked.first().is_none_or(|said| resolved(&root.join(path(said))) == resolved(root));
        if to_git(glob, top) {
            return Ok(Some(format!("{GIT}. Name a folder or an end, as src/** or *.md")));
        }
    }
    for said in asked {
        if unsure(said) {
            return Ok(Some(UNSURE.into()));
        }
        let Some(both) = both(root, said)? else { return Ok(Some(OUT.into())) };
        if both.iter().flatten().any(|part| folded(part) == ".git") {
            return Ok(Some(GIT.into()));
        }
    }
    Ok(None)
}

/// Whether a spec can be written without asking: only that of a feature that is known, was not begun and has no approval.
fn open(project: &Path, folder: Option<&String>) -> Found<bool> {
    let (features, states) = (load_features(project)?, seen(project, here)?);
    let Some((states, whole)) = states else { return Ok(true) }; // it is no project
    whole?;
    let feature = folder.and_then(|folder| feature_for_dir(&features, folder)).and_then(|one| of(one, "id").text());
    Ok(feature.and_then(|id| states.get(id)).is_some_and(|state| !state.begun() && !state.approved()))
}

pub fn writes(root: &Path, tool: &str, input: &Value) -> Found<Why> {
    let name = if tool == "NotebookEdit" { "notebook_path" } else { "file_path" };
    let Some(said) = of(input, name).text() else { return Ok(Some("the file is not said".into())) };
    if unsure(said) || !path(said).is_absolute() {
        return Ok(Some(UNSURE.into()));
    }
    let Some(both) = both(root, said)? else { return Ok(Some(OUT.into())) };
    if there(&path(said))?.is_some_and(|file| file.is_file() && file.nlink() > 1) {
        return Ok(Some("the file has another name too, and it changes with it".into()));
    }
    for parts in both {
        let names: Vec<String> = parts.iter().map(|part| folded(part)).collect();
        for (at, name) in names.iter().enumerate() {
            let next = names.get(at + 1).map(String::as_str);
            if ASKED.contains(&name.as_str()) || name.starts_with(".git") {
                return Ok(Some(format!("{name} decides what is checked, approved or run")));
            }
            if name == "progress" && matches!(next, Some("proofs" | "work")) {
                return Ok(Some("it is a record that proves something".into()));
            }
            if name == "hooks" && next.is_some_and(|next| next.ends_with(".sh")) {
                return Ok(Some("SMFF runs it when a feature moves".into()));
            }
            if name == "specs" {
                let place =
                    parts[..at].iter().filter(|part| *part != ".kiro").fold(root.to_owned(), |to, part| to.join(path(part)));
                if !open(&place, parts.get(at + 1))? {
                    return Ok(Some("it is of a spec that is approved, or that is of no feature that waits".into()));
                }
            }
        }
    }
    if let Some(place) = place_of(root, &path(said), &[&ASKED[..], &["progress", "specs", ".kiro", "hooks"]].concat())? {
        return Ok(Some(format!("{} leads to it, or Git or SMFF runs or reads it", place.display())));
    }
    Ok(None)
}
