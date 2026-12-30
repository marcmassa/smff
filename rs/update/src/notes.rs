//! What the person has to know of a plan, and its actions do not say: a line for each thing. It is not in the digest.

use crate::data::*;
use kernel::git_state::{Env, git_as};

use crate::build::LAUNCHER;
use crate::{beside, calls, modules, rendered};

/// Every project had this file until the version that is all in Rust.
const PYTHON: &str = ".agents/lib/inventory.py";

/// What the person will notice with the version that is all in Rust (R18): at most ten lines.
const NOTICED: [&str; 9] = [
    "SMFF no longer needs Python. Each of its commands needs its program, which is on this computer once for all the projects",
    "in a new clone on another computer the checks stop with exit 2, and say the order that brings the program; editing goes on",
    "it needs Git 2.38 or later",
    "team policy was retired, with its commands. These went too: add-steering, remove-steering, add-hook, remove-hook, profile, \
     add-agent, remove-examples, release-readiness, pilot-validate and capabilities. Edit .agents/agentic.json in their place",
    "a check that cannot look at something exits 2, and one that ends and leaves something running has it stopped: what has to go on \
     is declared as a stack",
    "the hooks of the project get no input and no terminal",
    "to stop verify or integrate stops the merge. To leave a verification at work there is verify --start",
    "while an update is not finished, only update-restore, help, version, program and order --stop work",
    "to go back: update-restore, in the SMFF checkout. It brings back every file, and the features, approvals and merges stay",
];

/// A clone would have no record of the install.
fn hidden(root: &Path) -> Option<String> {
    // Without Git nothing is ignored. Its fsmonitor is a program of the project.
    let args = ["--no-literal-pathspecs", "-c", "core.fsmonitor=false", "check-ignore", LAUNCHER, INVENTORY];
    let said = git_as(Env::All, root, &args, None, None).ok()?.text();
    (said.trim() == INVENTORY).then(|| {
        let place = crate::place_of(root);
        format!(
            "Git ignores {INVENTORY} and not .agents: a clone or another worktree of this project has no such record, and there \
             the commands in Rust do nothing. So that Git keeps it: git -C {place} add -f {INVENTORY}"
        )
    })
}

/// Whether this is the update from the last version in Python.
pub fn leaves_python(case: &Case) -> bool {
    case.installed.files.contains_key(PYTHON) && !case.release.files.contains_key(PYTHON)
}

pub fn notes(case: &Case, plan: &Plan) -> Found<Vec<String>> {
    let Case { root, release, .. } = case;
    let mut found = Vec::new();
    if leaves_python(case) {
        found.extend(NOTICED.iter().map(|line| format!("with this version, {line}")));
    }
    if release.files.contains_key(LAUNCHER) {
        found.extend(hidden(root));
    }
    found.extend(beside::notes(case, plan, &plan.actions)?);
    found.extend(modules::notes(case, plan)?);
    found.extend(calls::notes(case, plan)?);
    found.extend(rendered::notes(case, plan)?);
    Ok(found)
}
