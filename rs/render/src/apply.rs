//! `init --apply`: a project gets its roles, its CLIs and nothing of the examples. All is looked at and made in memory first, and
//! a refusal writes nothing. The manifest is written once, after all that it needs: until then the project is as before, and the
//! same order can be given again after a cut. Only what no order needs any more is deleted after it.
use std::time::SystemTime;

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::MANIFEST;
use base::json::Value;
use base::text::utf8;
use kernel::pending::{self, BRIEF};
use kernel::safe_fs::{self, Kind, Name};

use crate::adapters::{self, CLIS};
use crate::disk::Lock;
use crate::owned::{blocked, in_the_way};
use crate::project::{Project, json, list, put, text};
use crate::record::Record;
use crate::roles::{self, Card, DEFAULT};
use crate::{Quiet, SHORT, clean, context, disk, init, render, say, scaffold, warn};

const EXAMPLES: &str = "_template_subagents_examples";
const CURRENT: &str = "progress/current.md";
const AFTER: [(&str, &str); 3] = [
    ("None. Run /init before starting a feature.", "None. Run /spec on a pending feature."),
    ("- [ ] Shape the manifest with /init", "- [x] Manifest shaped with init --apply"),
    ("Run /init.", "Run /spec."),
];

#[derive(Default)]
struct Answers<'a> {
    clis: Vec<&'a str>,
    implementers: Vec<(String, Vec<String>)>,
    add: Vec<&'a str>,
    dry: bool,
}

fn answers<'a>(words: &[&'a str]) -> Found<Answers<'a>> {
    let (mut found, mut words) = (Answers::default(), words.iter().copied());
    while let Some(word) = words.next() {
        match word {
            "--clis" => found.clis = words.next().unwrap_or_default().split(',').filter(|cli| !cli.is_empty()).collect(),
            "--implementer" => found.implementers.push(roles::implementer(words.next().unwrap_or_default())?),
            "--add" => found.add.push(words.next().unwrap_or_default()),
            "--dry-run" => found.dry = true,
            "--yes" | "-y" => (),
            other => return wrong(format!("unknown init --apply option: {other}")),
        }
    }
    let known = CLIS.join(", ");
    if found.clis.is_empty() {
        return wrong(format!("--clis is required (one or more of: {known})"));
    }
    let strange: Vec<&str> = found.clis.iter().copied().filter(|cli| !CLIS.contains(cli)).collect();
    if !strange.is_empty() {
        return wrong(format!(
            "unknown CLI(s): {}. Known: {known}. For another CLI see .agents/BOOTSTRAP.md",
            strange.join(", ")
        ));
    }
    Ok(found)
}

/// The roles of the project, in their order, from the examples of its manifest.
fn made(manifest: &Value, asked: &Answers) -> Found<Vec<roles::Role>> {
    let examples = list(manifest, EXAMPLES)?;
    let example = |name: &str| examples.iter().find(|one| one.get("name").and_then(Value::text) == Some(name));
    let (Some(planner), Some(builder)) = (example(DEFAULT[0]), example(DEFAULT[1])) else {
        return wrong(format!("{MANIFEST} lacks the examples {} in {EXAMPLES}", DEFAULT.join(" and ")));
    };
    let mut found = vec![roles::from_example(planner)?];
    let builder = roles::from_example(builder)?;
    if asked.implementers.is_empty() {
        found.push(builder);
    } else {
        found.extend(asked.implementers.iter().map(|(name, globs)| roles::of_language(&builder, name, globs)));
    }
    for name in &asked.add {
        let Some(one) = example(name).filter(|_| !DEFAULT.contains(name)) else {
            let names: Vec<&str> =
                examples.iter().filter_map(|one| one.get("name")?.text()).filter(|name| !DEFAULT.contains(name)).collect();
            return wrong(format!("--add: '{name}' is not an optional role. There are: {}", names.join(", ")));
        };
        let mut role = roles::from_example(one)?;
        if let Value::Dict(items) = &mut role.entry {
            // Only one is the primary: architect-qa.
            put(items, "mode", text("subagent"));
        }
        found.push(role);
    }
    let names: Vec<&str> = found.iter().filter_map(|role| role.entry.get("name")?.text()).collect();
    if let Some((_, twice)) = names.iter().enumerate().find(|(at, name)| names[..*at].contains(name)) {
        return wrong(format!("duplicate sub-agent name: {twice}"));
    }
    Ok(found)
}

/// The manifest with those roles, and with no key of the template.
fn shaped(manifest: &Value, roles: &[roles::Role], clis: &[&str]) -> Value {
    let mut items = manifest.dict().unwrap_or_default().to_vec();
    items.retain(|(key, _)| {
        !matches!(key.as_str(), EXAMPLES | "_template_lifecycle" | "_template_steering_examples" | "_template_hooks_examples")
    });
    let mut targets: Vec<Value> = Vec::new();
    for cli in clis.iter().map(|cli| text(*cli)) {
        if !targets.contains(&cli) {
            targets.push(cli);
        }
    }
    put(&mut items, "subagents", Value::List(roles.iter().map(|role| role.entry.clone()).collect()));
    put(&mut items, "default_agent", text(DEFAULT[0]));
    put(&mut items, "target_clis", Value::List(targets));
    Value::Dict(items)
}

/// The examples of hooks that no list has: those that are as SMFF installed them, and those that stay.
fn hooks(project: &Project) -> Found<(Vec<Name>, Vec<String>)> {
    let registered: Vec<&str> = list(&project.manifest, "hooks")?
        .iter()
        .filter_map(|hook| hook.get("script")?.text())
        .map(|s| s.trim_start_matches("./"))
        .collect();
    let installed = project.inventory.as_ref().and_then(|data| data.get("files"));
    let (mut ours, mut stay) = (Vec::new(), Vec::new());
    if blocked(project, "hooks/any")?.is_some() {
        return Ok((ours, vec!["hooks".into()]));
    }
    for (file, kind) in safe_fs::list(&project.root, &Name::new("hooks")?)? {
        let path = format!("hooks/{file}");
        if !file.starts_with("on-") || !file.ends_with(".sh") || registered.contains(&path.as_str()) {
            continue;
        }
        let digest = installed.and_then(|files| files.get(&path)?.get("sha256")?.text());
        let place = Name::new(&path)?;
        let same = kind == Kind::File
            && digest.is_some()
            && safe_fs::read(&project.root, &place, None)?.is_some_and(|data| digest == Some(&sha256(&data)));
        if same { ours.push(place) } else { stay.push(path) }
    }
    Ok((ours, stay))
}

/// `progress/current.md` as SMFF installs it tells to run `/init`: after it, that is no longer so.
fn current(project: &Project) -> Found<Option<String>> {
    let Some(said) = project.text(CURRENT)? else { return Ok(None) };
    let mut new = said.clone();
    for (old, now) in AFTER {
        new = new.replace(old, now);
    }
    let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map_or(0, |since| since.as_secs());
    let today = kernel::git_state::moment(i64::try_from(now).unwrap_or_default());
    new = new.replacen("{YYYY-MM-DD}", base::text::cut(&today, 10), 1);
    Ok((new != said).then_some(new))
}

/// All that is in the way of what will be written, for all the CLIs.
fn way(project: &Project, asked: &Answers, cards: &[Card], current: bool) -> Found<Vec<String>> {
    let (context, record, mut found) = (context::build(project)?, Record::load(project), Vec::new());
    let names = cards.iter().map(|card| card.name.as_str()).chain([MANIFEST]).chain(current.then_some(CURRENT));
    for name in names {
        found.extend(blocked(project, name)?);
    }
    for cli in &asked.clis {
        let plan = adapters::plan(project, &context, cli, &record.of(cli))?;
        found.extend(in_the_way(project, &record, cli, &plan, std::iter::empty())?);
    }
    found.sort();
    found.dedup();
    Ok(found)
}

pub fn apply(lock: &Lock, words: &[&str]) -> Found<u8> {
    let mut project = Project::open(&lock.place)?;
    let before = project.bytes(MANIFEST)?;
    let brief = pending::left(&project.root, &project.root, Some(BRIEF))?;
    if !brief.is_empty() {
        let lines: Vec<String> = brief.iter().map(|one| format!("{}:{}: {}", one.file, one.line, one.what)).collect();
        return wrong(format!(
            "the brief, {BRIEF}, comes first, and nothing was changed. Correct this and run it again:\n{}",
            lines.join("\n")
        ));
    }
    if !list(&project.manifest, "subagents")?.is_empty() {
        return wrong(format!(
            "subagents[] is not empty: init --apply only runs on a FRESH manifest. Edit {MANIFEST} and render again instead"
        ));
    }
    let asked = answers(words)?;
    let roles = made(&project.manifest, &asked)?;
    project.manifest = shaped(&project.manifest, &roles, &asked.clis);
    let mut cards = Vec::new();
    for role in &roles {
        cards.extend(roles::cards(&project, role)?);
    }
    let current = current(&project)?;
    render::refuse(&way(&project, &asked, &cards, current.is_some())?)?;
    let (examples, stay) = hooks(&project)?;
    let coming: Vec<&str> = cards.iter().map(|card| card.name.as_str()).collect();
    let shape = init::shape(&project, &coming)?;
    if !shape.errors.is_empty() {
        return wrong(format!("nothing was changed. The manifest would not be complete:\n  {}", shape.errors.join("\n  ")));
    }
    let manifest = json(&project.manifest)? + "\n";
    let Some(manifest) = utf8(&manifest) else { return wrong(format!("{MANIFEST} has half a character")) };

    let names: Vec<&str> = roles.iter().filter_map(|role| role.entry.get("name")?.text()).collect();
    let plan = format!("sub-agents: {} | CLIs: {}", names.join(", "), asked.clis.join(", "));
    if asked.dry {
        say(&format!("init --apply (dry run, nothing written): {plan}"));
        return Ok(0);
    }

    for card in &cards {
        scaffold::create(&project, &card.name, &card.content)?;
    }
    let short = Quiet::new(SHORT);
    let rendered = clean::of(lock, &project, &[]).and_then(|_| {
        asked.clis.iter().try_for_each(|cli| {
            render::adapter(lock, &project, cli).map(|_| ()).map_err(|error| Trouble::Other(format!("{cli}: {error}")))
        })
    });
    drop(short);
    rendered
        .map_err(|error| Trouble::Other(format!("{error}\nThe manifest was not changed: correct it and run the same again")))?;
    if let Some(current) = current {
        disk::publish(&project.root, CURRENT, current.as_bytes())?;
    }
    for place in &examples {
        safe_fs::remove(&project.root, place)?;
    }
    if project.bytes(MANIFEST)? != before {
        return wrong(format!("{MANIFEST} changed while this worked, and it was not written over: run the same again"));
    }
    disk::publish(&project.root, MANIFEST, manifest.as_bytes())?;

    // From here the project is shaped. A render ends what a cut leaves, for it prunes too.
    say(&format!("init --apply: {plan}"));
    let (_, mut kept) = scaffold::prune(&project).map_err(|error| {
        Trouble::Other(format!("all is written, but a role that nobody uses is left: {error}. Run ./.agents/bootstrap.sh prune"))
    })?;
    kept.extend(stay);
    if !kept.is_empty() {
        say(&format!("kept, because somebody changed them or nothing records them: {}", kept.join(", ")));
    }
    let unwritten: Vec<&str> = cards.iter().filter(|card| card.unwritten).map(|card| card.name.as_str()).collect();
    if !unwritten.is_empty() {
        say(&format!("placeholders to replace (generated from agent-template): {}", unwritten.join(", ")));
    }
    match pending::left(&project.root, &project.root, None) {
        Ok(places) if places.is_empty() => {
            say("init: COMPLETE. Run ./check.sh --quiet, then restart your CLI to load the adapter.");
        }
        Ok(places) => say(&format!(
            "init: ADAPTING, {}. ./.agents/bootstrap.sh init --pending lists them; ./check.sh fails until none is left.",
            init::counted(places.len())
        )),
        Err(error) => {
            warn(&format!("WARN: what is left to write cannot be counted: {error}"));
            say("init: ADAPTING, and how many places are left to write is not known. ./check.sh fails until this is corrected.");
        }
    }
    Ok(0)
}
