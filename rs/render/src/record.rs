//! `.harness/generated.json`: which files the renders of this computer wrote, with the digest of each one.
use std::collections::BTreeMap;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::utf8;
use kernel::inventory::plain_path;
use kernel::python::loads;
use kernel::safe_fs::{self, Name};

use crate::project::{Project, json, text};

const RECORD: &str = ".harness/generated.json";
const IGNORE: &str = ".harness/.gitignore";

pub type Files = BTreeMap<String, String>;

#[derive(Clone, Default, PartialEq)]
pub struct Record {
    pub clis: BTreeMap<String, Files>,
    /// What `clean` left to the team, because somebody had changed it.
    pub kept: Files,
}

/// Where the files of a CLI can be.
pub fn places(cli: &str) -> &'static [&'static str] {
    match cli {
        "opencode" => &["opencode.json"],
        "gemini-cli" => &["GEMINI.md", ".gemini"],
        "claude-code" => &["CLAUDE.md", ".claude"],
        "cursor" => &[".cursor"],
        "codex" => &[".codex"],
        "antigravity" => &[".agents/hooks.json"],
        _ => &[],
    }
}

fn files(said: &Value, cli: Option<&str>) -> Found<Files> {
    let Some(items) = said.dict() else { return wrong("its files are not an object") };
    let mut found = Files::new();
    for (name, digest) in items {
        plain_path(&text(name))?;
        let within = |place: &&str| name.strip_prefix(*place).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'));
        if let Some(cli) = cli.filter(|cli| !places(cli).iter().any(within)) {
            return wrong(format!("{name} is in no place of {cli}"));
        }
        let digest =
            digest.text().filter(|said| said.len() == 64 && said.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')));
        let Some(digest) = digest else { return wrong(format!("{name} has no digest")) };
        found.insert(name.clone(), digest.into());
    }
    Ok(found)
}

fn read(project: &Project) -> Found<Record> {
    let Some(said) = safe_fs::read_text(&project.root, &Name::new(RECORD)?)? else { return Ok(Record::default()) };
    let Ok(said) = loads(&said) else { return wrong("it is not JSON") };
    if said.get("format_version") != Some(&Value::Int(1)) {
        return wrong("its format is not 1, the one that this version reads");
    }
    let Some(clis) = said.get("clis").and_then(Value::dict) else { return wrong("it has no clis") };
    let mut found = Record::default();
    for (cli, said) in clis {
        found.clis.insert(cli.clone(), files(said, Some(cli))?);
    }
    if let Some(kept) = said.get("kept") {
        found.kept = files(kept, None)?;
    }
    Ok(found)
}

impl Record {
    /// One with anything wrong is not believed at all, and that is said: then the header of each file says if it is generated.
    pub fn load(project: &Project) -> Self {
        read(project).unwrap_or_else(|error| {
            crate::warn(&format!("WARN: {RECORD} cannot be used, so the header of each file says if it is generated ({error})"));
            Self::default()
        })
    }

    pub fn of(&self, cli: &str) -> Files {
        self.clis.get(cli).cloned().unwrap_or_default()
    }

    /// A render works without it: that it cannot be written is only said.
    pub fn save(&self, project: &Project) {
        if let Err(error) = self.write(project) {
            crate::warn(&format!("WARN: {RECORD} was not written: {error}"));
        }
    }

    fn write(&self, project: &Project) -> Found<()> {
        let of = |files: &Files| Value::Dict(files.iter().map(|(name, digest)| (name.clone(), text(digest))).collect());
        let clis = self.clis.iter().map(|(cli, files)| (cli.clone(), of(files))).collect();
        let mut items = vec![("clis".into(), Value::Dict(clis)), ("format_version".into(), Value::Int(1))];
        if !self.kept.is_empty() {
            items.push(("kept".into(), of(&self.kept)));
        }
        let said = json(&Value::Dict(items))? + "\n";
        let Some(said) = utf8(&said) else { return wrong("a name in it has half a character") };
        let (root, name, ignore) = (&project.root, Name::new(RECORD)?, Name::new(IGNORE)?);
        if safe_fs::read(root, &name, None)?.is_some_and(|there| there == said.as_bytes()) {
            return Ok(());
        }
        if !safe_fs::exists(root, &ignore)? {
            safe_fs::replace(root, &ignore, b"*\n!installed.json\n")?;
        }
        safe_fs::replace(root, &name, said.as_bytes())
    }
}
