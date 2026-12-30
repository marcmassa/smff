//! Whether an update can begin (R9). One that could not end, or that would leave a project without what runs its commands, writes
//! nothing. `update-plan` says the same that stops `update-apply`.
use crate::data::*;
use std::fs::{self, DirBuilder};
use std::hash::{BuildHasher, RandomState};
use std::os::unix::fs::DirBuilderExt;
use std::path::PathBuf;
use std::process::Command;

use base::process::Commands;
use kernel::git_state::{Env, git_as};

use crate::beside;
use crate::build::{LAUNCHER, SOURCE};
use crate::plan::GOES;

/// What runs the commands. With those that go, these change together or not at all.
pub const TOGETHER: [&str; 7] =
    [".agents/bootstrap.sh", "check.sh", LAUNCHER, SOURCE, CATALOGUE, ".githooks/pre-commit", "hooks/run-hooks.sh"];
const OLDEST_GIT: (u64, u64) = (2, 38);
const SECONDS: u64 = 10;
/// The target of this computer, and what the program that a version asks for says of itself.
const ASK: &str = r#". "$1"; find_store; echo "$target"; exec bash "$1" "$2" --version"#;

/// Whether it is one of those that change together, and this update changes it.
pub fn changes(installed: &Record, one: &Action) -> bool {
    let had = installed.files.get(&one.path).and_then(|entry| entry.baseline.as_ref());
    TOGETHER.contains(&one.path.as_str()) && one.new.is_some() && had != one.new.as_ref() && one.current != one.new
}

/// All those that change together with this plan.
pub fn set<'a>(installed: &Record, plan: &'a Plan) -> Vec<&'a str> {
    let is_of = |one: &&Action| changes(installed, one) || one.act == Act::Remove && one.reason == GOES;
    plan.actions.iter().filter(is_of).map(|one| one.path.as_str()).collect()
}

/// The files that change together and that this update cannot change, because somebody changed or kept them.
fn in_the_way<'a>(case: &Case, plan: &'a Plan) -> Vec<(&'a Action, &'a str)> {
    let Case { release, installed, .. } = case;
    let mut found = Vec::new();
    for one in &plan.actions {
        let (name, comes) = (one.path.as_str(), one.new.is_some());
        let counts = if comes {
            changes(installed, one)
        } else {
            // One that goes. Not the file of a module that the project left out, nor what an earlier update left behind.
            !release.record.files.contains_key(name) && !one.reason.starts_with("module ") && !installed.unshipped.contains(name)
        };
        match one.act {
            Act::Conflict if counts => found.push((one, one.reason.as_str())),
            Act::Keep if counts && comes => found.push((one, "kept as the project's")),
            _ => {}
        }
    }
    found
}

pub fn together(case: &Case, plan: &Plan) -> Found<Option<String>> {
    let (root, found) = (case.root, in_the_way(case, plan));
    if found.is_empty() {
        return Ok(None);
    }
    let (mut moves, mut accept, mut keep, mut copies) = (Vec::new(), Vec::new(), Vec::new(), String::new());
    for (one, _) in &found {
        let name = one.path.as_str();
        match state(root, name)? {
            State::Blocked(_) => moves.push(name),
            now if one.new.is_some() => {
                accept.push(name);
                if now != State::Absent
                    && let Some(place) = beside::place(root, name)?
                {
                    copies += &format!(" and in {place}");
                }
            }
            _ => keep.push(name),
        }
    }
    let mut ways = Vec::new();
    if !moves.is_empty() {
        ways.push(format!("Put a plain file, or nothing, in the place of: {}", moves.join(", ")));
    }
    if !accept.is_empty() {
        ways.push(format!(
            "To take the ones of SMFF, with a copy of yours in {BACKUPS}{copies}, run in the SMFF checkout: {}",
            order("update-accept", root, &accept)
        ));
    }
    if !keep.is_empty() {
        ways.push(format!(
            "To leave yours here, though SMFF no longer uses them, run in the SMFF checkout: {}. To let them go, delete them",
            order("update-keep", root, &keep)
        ));
    }
    let named: Vec<String> = found.iter().map(|(one, why)| format!("{} ({why})", one.path)).collect();
    Ok(Some(format!(
        "these files change together or not at all, and they are not as SMFF left them: {}. {}. Then run update-plan again",
        named.join(", "),
        ways.join(". ")
    )))
}

fn policy(root: &Path) -> Found<Option<String>> {
    let active = optional::manifest(root)?.get("team_policy").is_some_and(|said| said.is_true());
    Ok(active.then(|| "`team` was retired: stay on this version, or take `team_policy` out of .agents/agentic.json".into()))
}

fn git(root: &Path) -> Option<String> {
    let (major, minor) = OLDEST_GIT;
    let needs = format!("SMFF needs Git {major}.{minor} or later");
    let said = match git_as(Env::All, root, &["--version"], None, None) {
        Ok(said) if said.well() => said.text(),
        Ok(_) => return Some(format!("{needs}, and the one here does not say its version")),
        Err(error) => return Some(format!("{needs}, and it cannot be run: {error}")),
    };
    let mut parts = said.trim().strip_prefix("git version ").unwrap_or_default().split(['.', ' ']).map(str::parse::<u64>);
    match (parts.next(), parts.next()) {
        (Some(Ok(one)), Some(Ok(two))) if (one, two) >= OLDEST_GIT => None,
        _ => Some(format!("{needs}, and here it says: {}", said.trim())),
    }
}

/// A folder of our own outside the project, only to ask. It goes with this value.
struct Asked(PathBuf);

impl Asked {
    fn new(source: &[u8]) -> Found<Self> {
        let place = std::env::temp_dir().join(format!("smff-ask-{:016x}", RandomState::new().hash_one(())));
        let failed = |error: std::io::Error| os_error(&error, &place);
        DirBuilder::new().mode(0o700).create(&place).map_err(failed)?;
        let asked = Self(place.clone());
        fs::create_dir_all(place.join(".agents/program")).map_err(failed)?;
        fs::write(place.join(SOURCE), source).map_err(failed)?;
        Ok(asked)
    }
}

impl Drop for Asked {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Why the program of a release does not run on this computer. The launcher of this checkout says it, never that of the project.
fn program(release: &Release, smff: &Path) -> Found<Option<String>> {
    if !release.files.contains_key(LAUNCHER) {
        return Ok(None);
    }
    let Some(asks) = release.files.get(SOURCE) else {
        return Ok(Some(format!("this version has no {SOURCE}, so nobody knows which program it asks for")));
    };
    let text = String::from_utf8_lossy(&asks.bytes).into_owned();
    let source = text.lines().next().unwrap_or_default();
    let launcher = smff.join(path(LAUNCHER));
    if state(smff, LAUNCHER)? == State::Absent {
        return refuse!("this checkout has no {LAUNCHER}");
    }
    let asked = Asked::new(&asks.bytes)?;
    let mut command = Command::new("bash");
    command.args(["-c", ASK, "smff"]).arg(&launcher).arg(&asked.0);
    let (target, why) = match Commands::new(1).execute(command, "the launcher", SECONDS) {
        Ok((well, out, errors)) => {
            let out = String::from_utf8_lossy(&out).into_owned();
            let (target, said) = out.split_once('\n').unwrap_or((&out, ""));
            if well && said.trim() == format!("smff {source}") {
                return Ok(None);
            }
            let errors = String::from_utf8_lossy(&errors).into_owned();
            let first = errors.lines().next().unwrap_or_default();
            let why = first.split_once(": ").map_or(first, |(_, why)| why);
            (target.to_string(), if why.is_empty() { "it is another program".into() } else { why.to_string() })
        }
        Err(Trouble::Stopped(signal)) => return Err(Trouble::Stopped(signal)),
        Err(error) => (String::new(), error.to_string()),
    };
    let target = if target.is_empty() { "<target>" } else { &target };
    let build = if text.lines().nth(1).is_some() { String::new() } else { format!(" {source}") };
    Ok(Some(format!(
        "this computer does not have the program of this version: {why}. With Rust, run in the SMFF checkout: ./rs/build.sh{build}. \
         Without Rust, ask for its file: on a computer with Rust, in a checkout of this same version, ./rs/build.sh --pack={target} \
         prints the order to run in the SMFF checkout here"
    )))
}

/// Why nothing of a plan can be applied; empty when it can.
pub fn refusals(case: &Case, plan: &Plan) -> Found<Vec<String>> {
    let all = [policy(case.root)?, git(case.root), program(case.release, case.smff)?, together(case, plan)?];
    Ok(all.into_iter().flatten().collect())
}
