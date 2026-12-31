//! What an agent reads to begin: the briefs, `next-phase`, `spec-check`, `approvals`, `trace`, `archive-log`. Its contract is `briefs.md`.
//!
//! `project` reads a project and `tasks` what its specs say; every command starts from them.
use std::io::{self, Write};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{readable, strip};
use kernel::events;

mod added;
mod approvals;
mod archive;
mod brief;
mod copy;
mod digest;
mod next;
mod passed;
mod phase;
mod project;
mod records;
mod review;
mod spec;
mod table;
pub mod tasks;
mod trace;

pub use approvals::Facts;
pub use brief::brief;

/// For `order`: what the spec of a feature has, and what it lacks.
pub fn facts(root: &str, feature: &Value, features: &[Value]) -> Found<Facts> {
    approvals::facts(&project::Project::at(root)?, feature, features)
}

/// The words of a command: `--name value` or `--name=value`, the flags, and the rest.
struct Words {
    root: String,
    values: Vec<(String, String)>,
    flags: Vec<String>,
    rest: Vec<String>,
}

fn words(args: &[String], valued: &[&str], flags: &[&str]) -> Found<Words> {
    let mut found = Words { root: ".".into(), values: Vec::new(), flags: Vec::new(), rest: Vec::new() };
    let mut args = args.iter();
    while let Some(one) = args.next() {
        let (name, value) = one.split_once('=').map_or((one.as_str(), None), |(name, value)| (name, Some(value.to_string())));
        if name == "--root" || valued.contains(&name) {
            let Some(value) = value.or_else(|| args.next().cloned()) else { return wrong(format!("{name} needs a value")) };
            if name == "--root" {
                found.root = value;
            } else {
                found.values.push((name.into(), value));
            }
        } else if flags.contains(&one.as_str()) {
            found.flags.push(one.clone());
        } else if one.starts_with('-') {
            return wrong(format!("unknown option {one}"));
        } else {
            found.rest.push(one.clone());
        }
    }
    Ok(found)
}

impl Words {
    /// The last value that was given.
    fn value(&self, name: &str) -> Option<&str> {
        self.values.iter().rfind(|(one, _)| one == name).map(|(_, value)| value.as_str())
    }

    fn has(&self, flag: &str) -> bool {
        self.flags.iter().any(|one| one == flag)
    }
}

/// What a command says, or its refusal, which is 1. Texts of the project are only shown.
fn told(name: &str, said: Found<String>) -> Found<u8> {
    match said {
        Ok(said) => {
            writeln!(io::stdout(), "{}", readable(&said))?;
            Ok(0)
        }
        Err(error @ Trouble::Stopped(_)) => Err(error),
        Err(error) => {
            let _ = writeln!(io::stderr(), "{}", readable(&format!("[FAIL] {name}: {error}")));
            Ok(1)
        }
    }
}

fn usage<T>(name: &str, options: &str, why: &str) -> Found<T> {
    wrong(format!("{name}: {why}\nUsage: ./.agents/bootstrap.sh {name}{options}"))
}

fn session(args: &[String], running: Option<&str>) -> Found<u8> {
    match words(args, &[], &[]) {
        Ok(asked) if asked.rest.is_empty() => told("brief", brief::brief(&asked.root, running)),
        Ok(asked) => usage("brief", "", &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => usage("brief", "", why.said()),
    }
}

fn waiting(args: &[String]) -> Found<u8> {
    let options = " [--feature-id X]... [--questions]";
    match words(args, &["--feature-id"], &["--questions"]) {
        Ok(asked) if asked.rest.is_empty() => {
            let ids: Vec<String> = asked.values.into_iter().map(|(_, id)| id).collect();
            told("approvals", approvals::approvals(&asked.root, &ids, !asked.flags.is_empty()))
        }
        Ok(asked) => usage("approvals", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => usage("approvals", options, why.said()),
    }
}

fn shorten(args: &[String]) -> Found<u8> {
    let options = " progress/<file>.md";
    match words(args, &[], &[]) {
        Ok(Words { root, rest, .. }) => match rest.as_slice() {
            [one] => told("archive-log", archive::archive(&root, one).map(|to| format!("archived to {to}"))),
            // Its contract: without a file, 1.
            [] => told("archive-log", usage("archive-log", options, "which file?")),
            _ => usage("archive-log", options, "one file at a time"),
        },
        Err(why) => usage("archive-log", options, why.said()),
    }
}

fn one_phase(args: &[String]) -> Found<u8> {
    let options = " [--feature-id X] [--phase N|title] [--workdir W]";
    match words(args, &["--feature-id", "--phase", "--workdir"], &[]) {
        Ok(asked) if asked.rest.is_empty() => {
            let [id, wanted, workdir] = ["--feature-id", "--phase", "--workdir"].map(|name| asked.value(name));
            told("phase-brief", phase::phase_brief(&asked.root, id, wanted, workdir))
        }
        Ok(asked) => usage("phase-brief", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => usage("phase-brief", options, why.said()),
    }
}

fn step(args: &[String], running: Option<&str>) -> Found<u8> {
    let options = " [--feature-id X] [--workdir W] [--json] [--no-brief] [--no-checks]";
    let asked = match words(args, &["--feature-id", "--workdir"], &["--json", "--no-brief", "--no-checks"]) {
        Ok(asked) if asked.rest.is_empty() => asked,
        Ok(asked) => return usage("next-phase", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => return usage("next-phase", options, why.said()),
    };
    // Before the checks: a stop has to end what they started.
    checks::turns::listen()?;
    let step = next::Asked {
        root: &asked.root,
        id: asked.value("--feature-id"),
        workdir: asked.value("--workdir"),
        checks: !asked.has("--no-checks"),
        brief: !asked.has("--no-brief"),
    };
    let step = match next::next(&step, running) {
        Ok(step) => step,
        Err(next::Stop::Judge(why)) => return Err(why),
        Err(next::Stop::Other(why)) => return told("next-phase", Err(why)),
    };
    if !asked.has("--json") {
        step.tell(&asked.root);
        return told("next-phase", Ok(step.text()));
    }
    match step.json() {
        // As it is: a program reads it.
        Ok(said) => {
            step.tell(&asked.root);
            writeln!(io::stdout(), "{said}")?;
            Ok(0)
        }
        Err(why) => told("next-phase", Err(why)),
    }
}

/// The text of an order for another agent. Once it is said it is told to the modules that listen, whose failure changes nothing.
fn order(name: &str, event: &str, root: &str, said: Found<(String, Value)>) -> Found<u8> {
    let (said, feature) = match said {
        Ok(said) => said,
        Err(why) => return told(name, Err(why)),
    };
    let code = told(name, Ok(said))?;
    let fields = [("feature".to_string(), feature.get("id").cloned().unwrap_or(Value::Null))];
    if let Ok(project) = project::Project::at(root) {
        events::emit(project.root(), event, None, Some(&fields), insight::LISTENERS);
    }
    Ok(code)
}

fn check_spec(args: &[String]) -> Found<u8> {
    let options = " --feature-id X";
    match words(args, &["--feature-id"], &[]) {
        Ok(asked) if asked.rest.is_empty() => {
            order("spec-check", "spec checked", &asked.root, spec::check(&asked.root, asked.value("--feature-id")))
        }
        Ok(asked) => usage("spec-check", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => usage("spec-check", options, why.said()),
    }
}

fn review_order(args: &[String]) -> Found<u8> {
    let options = " [--feature-id X] [--workdir W] [--lens a,b] [--lenses]";
    let asked = match words(args, &["--feature-id", "--workdir", "--lens"], &["--lenses"]) {
        Ok(asked) if asked.rest.is_empty() => asked,
        Ok(asked) => return usage("review-brief", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => return usage("review-brief", options, why.said()),
    };
    if asked.has("--lenses") {
        return told("review-brief", review::list(&asked.root));
    }
    let lenses = asked.value("--lens").unwrap_or_default();
    let lenses: Vec<&str> = lenses.split(',').map(strip).filter(|name| !name.is_empty()).collect();
    let said = review::brief(&asked.root, asked.value("--feature-id"), asked.value("--workdir"), &lenses);
    order("review-brief", "review started", &asked.root, said)
}

fn review_folder(args: &[String]) -> Found<u8> {
    let options = " [--to D] [--from W] [--feature-id X]";
    let asked = match words(args, &["--to", "--from", "--feature-id", "--workdir"], &[]) {
        Ok(asked) if asked.rest.is_empty() => asked,
        Ok(asked) => return usage("review-copy", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => return usage("review-copy", options, why.said()),
    };
    let [to, from, id, workdir] = ["--to", "--from", "--feature-id", "--workdir"].map(|name| asked.value(name));
    if let (Some(workdir), None) = (workdir, from) {
        let why = format!(
            "the worktree is --from {workdir}: --workdir names the copy for review-brief, and without --from the copy would have the main folder"
        );
        return told("review-copy", wrong(why));
    }
    match copy::copy(&copy::Asked { root: &asked.root, to, from, id }) {
        Ok((said, notes)) => {
            for note in notes {
                writeln!(io::stderr(), "{}", readable(&format!("[NOTE] {note}")))?;
            }
            told("review-copy", Ok(said))
        }
        Err(why) => told("review-copy", Err(why)),
    }
}

fn traced(args: &[String]) -> Found<u8> {
    let options = " [--feature-id X] [--workdir W] [--base C] [--all] [--write] [--force]";
    let asked = match words(args, &["--feature-id", "--workdir", "--base"], &["--all", "--write", "--force"]) {
        Ok(asked) if asked.rest.is_empty() => asked,
        Ok(asked) => return usage("trace", options, &format!("it takes no {}", asked.rest.join(" "))),
        Err(why) => return usage("trace", options, why.said()),
    };
    let ask = trace::Asked {
        root: &asked.root,
        id: asked.value("--feature-id"),
        workdir: asked.value("--workdir"),
        base: asked.value("--base"),
        all: asked.has("--all"),
        write: asked.has("--write"),
        force: asked.has("--force"),
    };
    match trace::trace(&ask) {
        Ok(trace::Said::Whole(said)) => told("trace", Ok(said)),
        Ok(trace::Said::Lacks(said)) => told("trace", Ok(said)).map(|_| 1),
        Ok(trace::Said::NotWritten(said)) => {
            writeln!(io::stderr(), "{}", readable(&said))?;
            Ok(2)
        }
        Err(why) => told("trace", Err(why)),
    }
}

/// The exit code of a command of this crate; None for another. `running` is the digest of the source of this
/// program. An error is printed there, and the exit code is 2.
pub fn serve(command: &str, args: &[String], running: Option<&str>) -> Option<Found<u8>> {
    match command {
        "brief" => Some(session(args, running)),
        "approvals" => Some(waiting(args)),
        "archive-log" => Some(shorten(args)),
        "phase-brief" => Some(one_phase(args)),
        "next-phase" => Some(step(args, running)),
        "review-brief" => Some(review_order(args)),
        "review-copy" => Some(review_folder(args)),
        "spec-check" => Some(check_spec(args)),
        "trace" => Some(traced(args)),
        _ => None,
    }
}
