//! Which branch is the main line, and where it is.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::json::Value;
use base::text::strip;
use kernel::optional;

use crate::aside::Aside;
use crate::git::seen;
use crate::list::{HERE, SERVER};
use crate::state::Records;

const MAIN_LINES: [&str; 4] = ["main", "master", "trunk", "develop"];
const GATES: [&str; 4] = ["approval", "checks", "merged", "review"];

/// The branch that receives finished work: its last commit here and in the server, and the folder that has it.
pub struct Main {
    pub name: String,
    pub here: Option<String>,
    pub server: Option<String>,
    pub folder: Option<PathBuf>,
    /// Its name as its folder has it, which can be with other capitals: by another one Git would not find that folder.
    pub written: String,
}

impl Main {
    /// The last commit of each one, that of here first.
    pub fn tips(&self) -> Vec<&str> {
        let mut found: Vec<&str> = self.here.iter().chain(&self.server).map(String::as_str).collect();
        found.dedup();
        found
    }

    /// The name of each of `tips`.
    pub fn names(&self) -> Vec<String> {
        let server = format!("origin/{}", self.name);
        let here = self.here.as_ref().map(|_| self.name.clone());
        here.into_iter().chain(self.server.is_some().then_some(server)).take(self.tips().len()).collect()
    }
}

fn setting() -> String {
    format!("\"proofs\" in {}", optional::MANIFEST)
}

/// `proof_code.settings`, of which only the name of the main line is used. The others are looked at too: what the Python refuses is not
/// a project that is half understood.
fn settings(manifest: &Value) -> Found<Option<String>> {
    let setting = setting();
    let Some(proofs) = manifest.get("proofs") else { return Ok(None) };
    let Some(all) = proofs.dict() else { return wrong(format!("{setting} must be an object")) };
    for (name, value) in all {
        let gate = GATES.contains(&name.as_str());
        if !gate && name != "main_line" {
            return wrong(format!("{setting} has no \"{name}\": it takes {} and main_line", GATES.join(", ")));
        }
        if gate && !matches!(value, Value::Bool(_)) {
            return wrong(format!("{setting}: {name} must be true or false"));
        }
        if !gate && value.text().is_none_or(|name| strip(name).is_empty()) {
            return wrong(format!("{setting}: main_line must be the name of a branch"));
        }
    }
    let full = manifest.get("verification").and_then(|all| all.get("require_full_before_done"));
    if proofs.get("checks") == Some(&Value::Bool(false)) && full.is_some_and(Value::is_true) {
        return wrong(format!(
            "{setting} turns \"checks\" off, and verification.require_full_before_done asks for them: take one out"
        ));
    }
    Ok(proofs.get("main_line").and_then(Value::text).map(String::from))
}

/// The settings that say it, and what to know of them. Those of the last commit of the folder where it is asked: with others, that nobody
/// saved, the main line would be a change as any other. A project can keep that file out of Git, and then it is the one of the folder.
pub fn settled(aside: &Aside, root: &Path, head: Option<&str>) -> Found<(Value, Option<String>)> {
    let saved = head.map(|head| Records::new(aside, None, head)?.read(optional::MANIFEST)).transpose()?.flatten();
    let now = optional::manifest(root);
    let Some(saved) = saved else {
        let now = now?;
        let said = settings(&now)?.map(|name| format!("{} says it, in no commit: the main line is {}", setting(), seen(&name)));
        return Ok((now, said));
    };
    let same = now.and_then(|now| settings(&now)).is_ok_and(|now| settings(&saved).is_ok_and(|saved| saved == now));
    let said = format!(
        "The {} of the folder is not that of its last commit, and only that one says here which is the main line",
        setting()
    );
    Ok((saved, (!same).then_some(said)))
}

/// `proof_code.main_line`: the branch of the settings, or else the only one that can be. For the Python a branch of here that is called
/// `origin/x` is the `x` of the server too. Here it is not: any person can make one, and what it has would count as received.
pub fn main_line(manifest: &Value, tips: &[(String, String)]) -> Found<String> {
    if tips.is_empty() {
        return wrong("this repository has no commit yet: make the first one");
    }
    let said = match settings(manifest)? {
        Some(name) => name,
        None => std::env::var("HARNESS_MAIN_BRANCH").unwrap_or_default(),
    };
    let said = said.strip_prefix("origin/").unwrap_or(&said);
    let there = |name: &&str| tips.iter().any(|(tip, _)| [HERE, SERVER].iter().any(|of| tip.strip_prefix(of) == Some(*name)));
    let able = if said.is_empty() { &MAIN_LINES[..] } else { &[said] };
    let found: Vec<&str> = able.iter().copied().filter(there).collect();
    let why = match found[..] {
        [name] => return Ok(name.into()),
        [] if said.is_empty() => format!("no branch is called {}", MAIN_LINES.join(", ")),
        [] => format!("there is no branch {}", seen(said)),
        _ => format!("more than one branch can be the main line: {}", found.join(", ")),
    };
    wrong(format!("{why}: write \"main_line\", the branch that receives finished work, in {}, and commit it", setting()))
}
