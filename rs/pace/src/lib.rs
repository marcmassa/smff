//! smff supplies the planner. Its worker also starts new sessions for unplanned commands.
use std::cell::Cell;
use std::path::Path;

use base::error::{Found, wrong};
use checks::run::{Prepare, Prepared};
use checks::{Asked, Check, Decides, Judge, Launch, Limits, Name, Outcome, Selected, turns};

pub mod affected;
pub mod groups;
pub mod plan;
pub mod run;
pub mod work;

/// check-worker phase ROOT WHERE FILE writes each outcome to FILE. check-worker setsid ARGV...
/// replaces the child in place. Neither form is an entry point in a normal build.
pub fn serve(command: &str, args: &[String], running: Option<&str>) -> Option<Found<u8>> {
    if command != turns::WORKER {
        return None;
    }
    Some(match args.split_first() {
        Some((mode, rest)) if mode == "phase" => work::main(rest, running),
        Some((mode, rest)) if mode == "setsid" => turns::session(rest),
        _ => wrong("check-worker is not written yet"),
    })
}

struct Planned<'a> {
    root: &'a Path,
    unknown: Option<&'static str>,
    report: &'a dyn Fn(String),
}

// Simple delegates selection here without a check reporter. Its None covers
// both first and full runs. Only a known selection failure gets a warning.
fn warn(line: String) {
    use std::io::{self, Write};
    let _ = writeln!(io::stderr(), "{line}");
}

pub fn planner(worktree: &Path) -> Box<dyn Decides + '_> {
    Box::new(Planned { root: worktree, unknown: None, report: &warn })
}

/// Prepare one check with this planner. Decides::select has neither the previous
/// base nor a reporter. Capture both here, before prepare removes the entry.
pub fn prepare(judge: &Judge, check: &Check, options: Prepare<'_>) -> Found<Prepared> {
    let previous = check.get("id").and_then(|v| v.text()).and_then(|id| options.cache.as_ref()?.get(&format!("{id}#base")));
    let unknown = match previous {
        None => None,
        Some(_) if options.whole => None,
        Some(base) if base.get("command") != check.get("command") => Some("the command changed since the saved base"),
        Some(_) => Some("Git changes from the saved base are unavailable"),
    };
    // At most one fallback per selection. Flush it even if stack preparation fails.
    let warning = Cell::new(None);
    let planned = Planned { root: judge.root(), unknown, report: &|line| warning.set(Some(line)) };
    let report = options.report;
    let result = checks::run::prepare(judge, check, Prepare { decides: &planned, report: &mut *report, ..options });
    if let Some(line) = warning.take() {
        report(line);
    }
    result
}

impl Decides for Planned<'_> {
    fn wrong(&self, checks: &[Check]) -> Found<Option<String>> {
        plan::wrong(checks)
    }

    fn select(&self, check: &Check, changed: Option<&[Name]>) -> Found<Selected> {
        affected::select_reporting(self.root, check, changed, self.unknown, self.report)
    }

    fn supervise(&self, run: Launch, limits: &Limits) -> Found<u8> {
        groups::supervise(run, limits)
    }

    fn run(&self, judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
        work::run(judge, asked, tell)
    }
}
