//! One render, in the order that protects it: the plan in memory, what is in the way, what is moved aside, the record with the old
//! and the new names, the files, and the record with what is there, also when it failed. One that is killed leaves no generated
//! file without a name, and the next one ends it.

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use kernel::safe_fs::{self, Kind, Name};

use crate::adapters::{self, Plan};
use crate::context::{self, Context};
use crate::disk::{self, Lock};
use crate::owned::{blocked, in_the_way, left_over};
use crate::project::Project;
use crate::record::{Files, Record};
use crate::{say, scaffold, warn};

struct Render<'a> {
    project: &'a Project,
    plan: Plan,
    context: Context,
    /// What the record had for this CLI.
    before: Files,
    /// A file that this computer did not write as it is may be of the person, or hold an edit: it is moved, not lost.
    careful: bool,
}

pub fn render(lock: &Lock, cli: &str) -> Found<()> {
    let project = Project::open(&lock.place)?;
    let changed = adapter(lock, &project, cli)?;
    let pruned = scaffold::prune(&project)?;
    if !pruned.0.is_empty() {
        // What stays is said when something goes, and not in every render.
        scaffold::say_pruned(&pruned);
    }
    let made = scaffold::steering(&project)?;
    if !made.is_empty() {
        say(&format!("Created missing steering examples: {}", made.join(", ")));
    }
    say(if changed || !pruned.0.is_empty() || !made.is_empty() {
        "Done. Restart your CLI to activate SMFF."
    } else {
        "Done. Nothing had to change."
    });
    Ok(())
}

/// What is in the way of the files of a project, all of it, or nothing.
pub fn refuse(found: &[String]) -> Found<()> {
    if found.is_empty() {
        return Ok(());
    }
    wrong(format!(
        "nothing was changed. This would replace what SMFF has no record of writing, or write through a link: move each one to \
         another place, such as docs/previous/, and run it again:\n  {}",
        found.join("\n  ")
    ))
}

/// The files of one CLI, by the manifest that `project` has: `init --apply` gives one that is not written yet. Whether anything
/// changed.
pub fn adapter(lock: &Lock, project: &Project, cli: &str) -> Found<bool> {
    let context = context::build(project)?;
    let mut record = Record::load(project);
    let before = record.of(cli);
    let plan = adapters::plan(project, &context, cli, &before)?;
    refuse(&in_the_way(project, &record, cli, &plan, context.cards.iter().map(|(name, _)| name.as_str()))?)?;
    if !context.stack.is_empty() {
        say(&format!("Detected stack: {}", context.stack.join(", ")));
    }
    context.warned.iter().chain(&plan.warned).for_each(|line| warn(&format!("  {line}")));
    say(&format!("Rendering adapter for: {cli}"));

    let careful = !lock.copied;
    let render = Render { project, plan, context, before, careful };
    render.move_aside()?;
    let new: Files = render.plan.files.iter().map(|(name, content)| (name.clone(), sha256(content))).collect();
    record.kept.retain(|name, _| !new.contains_key(name));
    let mut all = render.before.clone();
    all.extend(new.clone());
    record.clis.insert(cli.into(), all);
    record.save(project);
    let written = render.write(&record.kept);
    record.clis.insert(cli.into(), render.there(&new));
    record.save(project);
    written
}

/// Generated files that nothing makes any more, and why: what the plan retires, and what an entry that left the manifest had.
pub fn left(project: &Project, plan: &Plan, before: &Files, theirs: &Files) -> Found<Vec<(String, String)>> {
    let mut found = plan.retired.clone();
    for (folder, keep) in &plan.folders {
        // Through a link nothing is ours: a render refuses it, and a check says it.
        if blocked(project, &format!("{folder}/any"))?.is_some() {
            continue;
        }
        for (file, kind) in safe_fs::list(&project.root, &Name::new(folder)?)? {
            let name = format!("{folder}/{file}");
            if kind != Kind::File || keep.contains(&file) || theirs.contains_key(&name) {
                continue;
            }
            let ours = |data: Vec<u8>| before.get(&name) == Some(&sha256(&data)) || left_over(&name, &data);
            if safe_fs::read(&project.root, &Name::new(&name)?, None)?.is_some_and(ours) {
                found.push((name, "no longer in .agents/agentic.json".into()));
            }
        }
    }
    Ok(found)
}

impl Render<'_> {
    fn read(&self, name: &str) -> Found<Option<Vec<u8>>> {
        safe_fs::read(&self.project.root, &Name::new(name)?, None)
    }

    fn as_written(&self, name: &str, data: &[u8]) -> bool {
        self.before.get(name).is_some_and(|digest| *digest == sha256(data))
    }

    fn move_aside(&self) -> Found<()> {
        if !self.careful {
            return Ok(());
        }
        for (name, content) in &self.plan.files {
            if self.read(name)?.is_some_and(|data| data != *content && !self.as_written(name, &data)) {
                let to = disk::set_aside(&self.project.root, name)?;
                say(&format!("  moved: {name} to {to} (it is not as this computer wrote it)"));
            }
        }
        Ok(())
    }

    /// Whether anything changed. What is already as it has to be is not written again.
    fn write(&self, theirs: &Files) -> Found<bool> {
        let mut changed = false;
        for (name, content) in &self.context.cards {
            if scaffold::create(self.project, name, content)? {
                say(&format!("  CREATED: {name} (a role without its card)"));
                changed = true;
            }
        }
        for (name, content) in &self.plan.files {
            if self.read(name)?.as_ref() != Some(content) {
                disk::publish(&self.project.root, name, content)?;
                say(&format!("  WROTE: {name}"));
                changed = true;
            }
        }
        let mut failed = Vec::new();
        for (name, why) in left(self.project, &self.plan, &self.before, theirs)? {
            match self.take_away(&name) {
                Ok(None) => say(&format!("  REMOVED: {name} ({why})")),
                Ok(Some(to)) => {
                    say(&format!("  REMOVED: {name} ({why}); it is not as this computer wrote it, so it is now {to}"))
                }
                Err(error) => failed.push(format!("{name} ({why}) was not removed: {error}")),
            }
            changed = true;
        }
        if failed.is_empty() { Ok(changed) } else { wrong(failed.join("\n  ")) }
    }

    fn take_away(&self, name: &str) -> Found<Option<String>> {
        let same = self.read(name)?.is_some_and(|data| self.as_written(name, &data));
        if self.careful && !same {
            return disk::set_aside(&self.project.root, name).map(Some);
        }
        safe_fs::remove(&self.project.root, &Name::new(name)?).map(|()| None)
    }

    /// The files of this CLI that are there, with what this computer wrote in each one.
    fn there(&self, new: &Files) -> Files {
        let mut found = Files::new();
        for (name, digest) in new.iter().chain(&self.before) {
            let now = match self.read(name) {
                Ok(None) | Err(Trouble::Missing(_)) => continue,
                Ok(Some(data)) => Some(sha256(&data)),
                Err(_) => None,
            };
            let digest = if now.is_some() && now.as_ref() == new.get(name) { new.get(name) } else { Some(digest) };
            found.extend(digest.map(|digest| (name.clone(), digest.clone())));
        }
        found
    }
}
