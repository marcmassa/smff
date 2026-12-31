//! What other crates need of a render. An update: what one would do now, and to do it. It keeps the copies and its own journal, so
//! nothing is moved aside, and what is printed is left to it. `create`: to register the conventions of a new project.
use std::collections::BTreeMap;
use std::path::Path;

use base::error::Found;
use base::files::MANIFEST;
use base::json::Value;
use base::text::{from_os, utf8};

pub use crate::disk::Lock;
use crate::owned::in_the_way;
pub use crate::project::Coming;
use crate::project::{Project, json, list, put, text};
use crate::record::Record;
use crate::{NOTHING, Quiet, WARNINGS, adapters, context, disk, render, scaffold};

/// The turn to render in a project, or to change what a render reads. It waits for whoever has it.
pub fn lock(root: &Path) -> Found<Lock> {
    let mut lock = disk::lock(&from_os(root.as_os_str()))?;
    lock.copied = true;
    Ok(lock)
}

/// Each file that the render of a CLI writes, with its content, or that it takes away: None. Some may be so already. What such a render
/// would refuse is an error here. `coming`: what an update that is only planned brings.
pub fn would(root: &Path, cli: &str, coming: Option<&Coming>) -> Found<BTreeMap<String, Option<Vec<u8>>>> {
    let _quiet = Quiet::new(NOTHING);
    let project = Project::before(&from_os(root.as_os_str()), coming)?;
    let (context, record) = (context::build(&project)?, Record::load(&project));
    let before = record.of(cli);
    let plan = adapters::plan(&project, &context, cli, &before)?;
    render::refuse(&in_the_way(&project, &record, cli, &plan, context.cards.iter().map(|(name, _)| name.as_str()))?)?;
    let gone = render::left(&project, &plan, &before, &record.kept)?.into_iter().map(|(name, _)| name);
    let roles = scaffold::leaving(&project)?.0.into_iter().flat_map(|(_, files, _)| files);
    let mut found: BTreeMap<_, _> = gone.chain(roles.map(|name| name.as_str().to_owned())).map(|name| (name, None)).collect();
    let made = context.cards.into_iter().chain(scaffold::lacks_steering(&project)?);
    // One with half a character is refused when it is written.
    let bytes = |content: String| utf8(&content).map_or_else(Vec::new, |content| content.into_owned().into_bytes());
    found.extend(made.map(|(name, content)| (name, Some(bytes(content)))));
    found.extend(plan.files.into_iter().map(|(name, content)| (name, Some(content))));
    Ok(found)
}

pub fn render(lock: &Lock, cli: &str) -> Found<()> {
    let _quiet = Quiet::new(WARNINGS);
    render::render(lock, cli)
}

/// `steering/global-conventions.md`, which is written already, enters the manifest for every role, and each CLI there gets it.
pub fn conventions(root: &Path) -> Found<()> {
    const NAME: &str = "global-conventions";
    let _quiet = Quiet::new(NOTHING);
    let lock = disk::lock(&from_os(root.as_os_str()))?;
    let mut manifest = Project::open(&lock.place)?.manifest;
    let mut all = list(&manifest, "steering")?.to_vec();
    all.retain(|one| one.get("name").and_then(Value::text) != Some(NAME));
    all.push(Value::Dict(vec![
        ("name".into(), text(NAME)),
        ("file".into(), text(format!("steering/{NAME}.md"))),
        ("description".into(), text("")),
        ("applies_to".into(), Value::List(vec![text("*")])),
    ]));
    if let Value::Dict(items) = &mut manifest {
        put(items, "steering", Value::List(all));
    }
    disk::publish(root, MANIFEST, (json(&manifest)? + "\n").as_bytes())?;
    list(&manifest, "target_clis")?.iter().filter_map(Value::text).try_for_each(|cli| render::render(&lock, cli))
}
