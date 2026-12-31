//! The release that this checkout exports, made in memory: SMFF's files, the documents that a new project begins with, and the
//! inventory of all of it.

use crate::data::*;
use base::json::pretty;
use kernel::inventory;

use crate::source;

pub const LAUNCHER: &str = ".agents/program/run.sh";
pub const SOURCE: &str = ".agents/program/source";
pub const IGNORE: &str = ".gitignore";
const LICENCE: &str = ".agents/LICENSE";
const SKILLS: &str = ".agents/skills";

/// All of these have to be here.
const NEEDED: [&str; 9] = [
    "AGENTS.md",
    "check.sh",
    IGNORE,
    "docs/sdd.md",
    "hooks/run-hooks.sh",
    "hooks/on-spec-created_validate.sh",
    "hooks/on-feature-done_notify.sh",
    "hooks/on-check-pass_ci.sh",
    "specs/README.md",
];
/// From `.agents/skeletons/`, in place of the documents of the source.
const DOCUMENTS: [&str; 3] = ["PROJECT.md", "README.md", "DESIGN.md"];
/// Those that are here: a checkout can lack the pages of a module that is not chosen.
const PAGES: &str = "docs/compatibility.md docs/maintenance.md docs/workflow-contract.md \
    docs/framework-map.md docs/framework-overview.md docs/framework-workflow.md \
    docs/framework-customization.md docs/quality-checks.md docs/check-plan.md docs/factory.md docs/telemetry.md \
    docs/context-digest.md docs/panel.md docs/orders.md docs/create.md docs/room.md docs/talk.md docs/changes.md .githooks/pre-commit \
    .githooks/README.md";

const FEATURES: &str = r#"{
  "project": "smff:write The project's name",
  "description": "The features of this project and the rules for working on them",
  "rules": {
    "maxConcurrent": 1,
    "requireSpec": true,
    "requireTests": true,
    "requireCheck": true,
    "validStatus": [
      "pending",
      "spec_ready",
      "in_progress",
      "done",
      "blocked"
    ]
  },
  "features": []
}
"#;
const STATE: [(&str, &str); 6] = [
    ("feature_list.json", FEATURES),
    (
        "progress/current.md",
        "# Current Session State — {YYYY-MM-DD}\n\n## Active Task\n\nNone. Run /init before starting a feature.\n\n\
         ## Progress\n\n- [ ] Shape the manifest with /init\n\n## Pending\n\n- None\n\n## Blockers\n\n- None\n\n\
         ## Next Step\n\nRun /init.\n",
    ),
    (
        "progress/progress.md",
        "# Progress Log\n\nAppend-only chronological log of project progress.\n\n## Entry Format\n\n```\n\
         {YYYY-MM-DD} | {type} | {brief title} | {affected files} | {next step}\n```\n",
    ),
    ("progress/backlog.md", "# Backlog\n\nPrioritized list of pending features for the project. Empty until the first one.\n"),
    ("progress/decisions.md", "# Decisions\n\nAppend-only log of architectural decisions.\n"),
    ("progress/handoff.md", "# Handoff\n\nThe handoff is `progress/current.md`: what is done, what is not, and the next step.\n"),
];

/// Written once at the install; from then on they are of the project.
const SEEDS: [&str; 8] =
    ["feature_list.json", "PROJECT.md", "DESIGN.md", "README.md", "LICENSE", "SECURITY.md", IGNORE, MANIFEST];
const SEED_FOLDERS: [&str; 10] = [
    "progress/",
    "steering/",
    "examples/",
    ".agents/subagents/architect-qa/",
    ".agents/subagents/harness/",
    ".agents/subagents/spec-author/",
    ".agents/subagents/implementer/",
    ".agents/subagents/reviewer/",
    ".agents/subagents/templates/",
    "hooks/on-",
];

pub fn is_seed(name: &str) -> bool {
    SEEDS.contains(&name)
        || SEED_FOLDERS.iter().any(|folder| name.starts_with(folder))
        || name.starts_with(".agents/skills/") && name.matches('/').count() > 2
        || name.starts_with("specs/") && name != "specs/README.md" && !name.starts_with("specs/templates/")
}

type Files = BTreeMap<String, Piece>;

pub fn made(text: impl Into<Vec<u8>>) -> Piece {
    Piece { bytes: text.into(), mode: 0o644 }
}

/// What an install does not list, a new project does not get: caches and what is of this computer.
fn stays_here(name: &str) -> bool {
    let last = name.rsplit('/').next().unwrap_or(name);
    matches!(last, ".git" | ".harness" | "__pycache__" | "node_modules")
        || last.ends_with(".pyc")
        || name.ends_with("subagents/templates")
        || name.strip_prefix(SKILLS).is_some_and(|rest| !matches!(rest, "" | "/README.md" | "/sync-skills.sh"))
}

fn read(smff: &Path, name: String, files: &mut Files) -> Found<()> {
    let Some(found) = piece(smff, &name)? else { return refuse!("{name} went while it was read") };
    files.insert(name, found);
    Ok(())
}

/// Every file below a folder. A link there is an error: the project would lack it.
fn below(smff: &Path, folder: &str, files: &mut Files) -> Found<()> {
    source::walk(smff, vec![folder.into()], stays_here, |name, is_file| {
        if is_file {
            read(smff, name, files)
        } else {
            refuse!("{name} of the source is a link, or no file: nothing was exported")
        }
    })
}

/// The names of `--modules`: with a comma between them, or `none`. All have to be whole here.
fn chosen(smff: &Path, catalogue: &Catalogue, asked: Option<&str>) -> Found<Vec<String>> {
    optional::selection(smff, smff)?;
    let (names, start) = match asked {
        None => (catalogue.names().map(String::from).collect(), "an export without --modules carries every module, and"),
        Some(said) => {
            let names = if said == "none" { Vec::new() } else { said.split(',').map(|name| Value::Text(name.into())).collect() };
            (optional::valid(&Value::List(names), catalogue, "--modules")?, "--modules:")
        }
    };
    for name in &names {
        if !optional::installed(smff, name)? {
            let lacks = optional::lacks(smff, name)?;
            return refuse!("{start} this checkout does not have the module {}{lacks}", quoted(name));
        }
    }
    Ok(names)
}

/// A project tracks its specs and which program it asks for.
fn ignored(said: &str) -> String {
    let goes = |line: &str| {
        let line = line.strip_suffix('\n').unwrap_or(line);
        line.strip_prefix('!').unwrap_or(line).starts_with("/specs/") || line == "/.agents/program/source"
    };
    said.split_inclusive('\n').filter(|line| !goes(line)).collect()
}

pub fn written(value: &Value) -> Found<Vec<u8>> {
    let mut text = String::new();
    pretty(value, 0, &mut text)?;
    Ok((text + "\n").into_bytes())
}

/// Leave only the core and `names`, and say so in the manifest. Gives what the manifest lost.
fn select(smff: &Path, catalogue: &Catalogue, names: Option<&[String]>, files: &mut Files) -> Found<Vec<String>> {
    let is_out = |module: Option<&str>| module.is_some_and(|module| names.is_some_and(|names| !has(names, module)));
    let before = optional::manifest(smff)?;
    let Value::Dict(mut manifest) = before.clone() else { return refuse!("{MANIFEST} must be an object") };
    let mut lost = Vec::new();
    for module in catalogue.names().filter(|name| is_out(Some(name))) {
        lost.extend(optional::settings_on(smff, module, smff)?);
    }
    // The whole object: only the module reads it.
    manifest.retain(|(key, _)| !lost.iter().any(|setting| setting.split('.').next() == Some(key)));
    if let Some(Value::List(commands)) = member(&mut manifest, "commands") {
        commands.retain(|command| {
            let file = command.get("body_file").and_then(Value::text).unwrap_or_default();
            let goes = is_out(owner(file, catalogue));
            if goes {
                lost.push(format!("/{}", command.get("name").and_then(Value::text).unwrap_or_default()));
            }
            !goes
        });
    }
    files.retain(|name, _| !is_out(owner(name, catalogue)));
    match names {
        None => manifest.retain(|(key, _)| key != "modules"),
        Some(names) => put(&mut manifest, "modules", list(names)),
    }
    let manifest = Value::Dict(manifest);
    if manifest != before {
        let Some(piece) = files.get_mut(MANIFEST) else { return refuse!("the source does not have {MANIFEST}") };
        piece.bytes = written(&manifest)?;
    }
    Ok(lost)
}

/// The inventory of a new install, its names in order.
fn inventory_of(smff: &Path, files: &Files) -> Found<Value> {
    let declared = inventory::declared(smff)?;
    let format = |kind: &str| -> Found<Value> {
        let found = declared.get("formats").and_then(|all| all.get(kind)?.get("current"));
        found.cloned().map_or_else(|| refuse!("versions.json does not say the format of {kind}"), Ok)
    };
    let entry = |(name, piece): (&String, &Piece)| {
        let owner = if is_seed(name) { "seed" } else { "framework" };
        let entry = dict([("ownership", text(owner)), ("sha256", text(sha256(&piece.bytes)))]);
        (name.clone(), Value::Dict(entry))
    };
    Ok(object([
        ("files", Value::Dict(files.iter().map(entry).collect())),
        ("format_version", format("inventory")?),
        ("framework_version", declared.get("framework_version").cloned().unwrap_or(Value::Null)),
        ("manifest_format", format("manifest")?),
        ("work_record_format", format("work_record")?),
    ]))
}

pub struct Built {
    pub release: Release,
    /// The modules, when they were asked for.
    pub chosen: Option<Vec<String>>,
    /// The settings and commands that the manifest lost with the modules that are not here.
    pub lost: Vec<String>,
}

/// The release of this checkout, with every module or with those of `modules`. It writes nothing.
pub fn build(smff: &Path, modules: Option<&str>) -> Found<Built> {
    inventory::check_manifest(smff, smff)?;
    let installed = inventory::load(smff, smff)?.is_some();
    let catalogue = optional::catalogue(smff)?;
    let names = chosen(smff, &catalogue, modules)?;

    let (mut files, mut missing) = (Files::new(), Vec::new());
    below(smff, ".agents", &mut files)?;
    let mut wanted: Vec<(String, &str)> = NEEDED.iter().map(|name| (name.to_string(), *name)).collect();
    wanted.extend(DOCUMENTS.iter().map(|name| (format!(".agents/skeletons/{name}"), *name)));
    // The licence of SMFF travels with its files. In an installed project LICENSE is that of the project.
    if !files.contains_key(LICENCE) {
        wanted.push(("LICENSE".into(), LICENCE));
    }
    for (from, to) in wanted {
        match piece(smff, &from)? {
            Some(found) => drop(files.insert(to.into(), found)),
            None => missing.push(from),
        }
    }
    if !missing.is_empty() {
        return refuse!("the source does not have {}", missing.join(", "));
    }
    for name in PAGES.split(' ') {
        if let Some(found) = piece(smff, name)? {
            files.insert(name.into(), found);
        }
    }
    below(smff, "specs/templates", &mut files)?;
    for name in source::names(smff, "steering")?.into_iter().filter(|name| name.ends_with(".md")) {
        read(smff, format!("steering/{name}"), &mut files)?;
    }
    files.extend(STATE.map(|(name, text)| (name.into(), made(text))));
    if let Some(found) = files.get_mut(IGNORE) {
        let Ok(said) = std::str::from_utf8(&found.bytes) else { return refuse!("{IGNORE} of the source is not text") };
        *found = made(ignored(said));
    }
    let chosen = modules.map(|_| names);
    let lost = select(smff, &catalogue, chosen.as_deref(), &mut files)?;
    // An installed copy passes on what it asks for. Only a checkout has the source.
    if !installed && files.contains_key(LAUNCHER) {
        files.insert(SOURCE.into(), made(source::request(smff)?));
    }
    let record = Record::of(inventory_of(smff, &files)?);
    Ok(Built { release: Release { root: smff.into(), files, record, catalogue }, chosen, lost })
}

impl Release {
    /// The inventory as a file, without what was already in the project and stays as it was.
    pub fn inventory_without(&self, stays: &[&str]) -> Found<Piece> {
        let Value::Dict(mut document) = self.record.document.clone() else { return wrong("the inventory is no object") };
        if let Some(Value::Dict(files)) = member(&mut document, "files") {
            files.retain(|(name, _)| !stays.contains(&name.as_str()));
        }
        Ok(made(written(&Value::Dict(document))?))
    }
}
