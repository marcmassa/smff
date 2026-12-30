//! `check`, which is `check.sh`: the gate that closes a feature. Its contract is `gate-sections.md`.
//!
//! Two processes. The outer one takes the turn of the computer, starts the other in it, and watches: when that one is stopped by
//! the limits, killed or broken, it takes away the pass that was kept before. The inner one looks at every section.
use std::env;
use std::fs::{self, DirBuilder, File};
use std::io::{self, Write};
use std::os::unix::fs::DirBuilderExt;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::Arc;
use std::time::{Instant, SystemTime};

use base::error::{Found, Trouble, wrong};
use base::text::{from_os, path};
use checks::{Launch, limits, turns};
use kernel::{inventory, judge, look, optional};

mod content;
mod options;
mod quiet;
mod run;
mod sections;

use options::Options;
use run::{Pass, Run, say};

pub const LAUNCHER: &str = ".agents/bootstrap.sh";
/// In the private folder of a run: how it began, and with `--quiet` all that it says.
const BEGAN: &str = "began";
const LOG: &str = "log";

pub fn main(args: &[String], running: Option<&str>) -> Found<u8> {
    let mut options = Options::of(args)?;
    turns::listen()?;
    let running = running.unwrap_or_default();
    let root = path(&options.root).canonicalize().map_err(|e| Trouble::Other(format!("check.sh: {}: {e}", options.root)))?;
    // G4: before a result that was kept is used.
    judge::of(&root, running)?;
    can_begin(&root)?;
    match options.inside.take() {
        Some(folder) => inner(&root, &options, &path(&folder), running),
        None => outer(&root, &options, args),
    }
}

/// A format that nobody knows, or a project without its launcher, is no failure of a section: nothing could be looked at.
/// A manifest that cannot be read is one.
fn can_begin(root: &Path) -> Found<()> {
    if !run::is_there(root, LAUNCHER)? {
        return wrong(format!("check.sh: {LAUNCHER} is missing: restore it from Git, or with update-plan in your SMFF checkout"));
    }
    if let Ok(manifest) = optional::manifest(root)
        && let Some(version) = manifest.get("version")
    {
        inventory::require_format(root, "manifest", version)?;
    }
    Ok(())
}

/// A folder of the person alone, deleted at the end, also by a signal.
struct Folder(PathBuf);

impl Folder {
    fn new() -> Found<Self> {
        let place = env::temp_dir().join(format!("smff-check-{}", turns::nonce()));
        DirBuilder::new()
            .mode(0o700)
            .create(&place)
            .map_err(|e| Trouble::Other(format!("check.sh: cannot keep the output in {}: {e}", place.display())))?;
        Ok(Self(place))
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn outer(root: &Path, options: &Options, args: &[String]) -> Found<u8> {
    let folder = Folder::new()?;
    // With a manifest that cannot be read there is no plan, and each section says why it fails.
    let planned = Ok(turns::planned(root).unwrap_or(false));
    let ended = turns::delivery(root, inside(root, options, args, &folder.0)?, planned, pace::planner);
    // Who asked to stop did not say that the code is wrong. A failure that was seen before has taken the pass away already.
    if let Err(stop @ Trouble::Stopped(_)) = ended {
        return Err(stop);
    }
    let began = look::read(&folder.0.join(BEGAN), 64 * 1024);
    // It writes that file before the first section. Without it, nothing was looked at.
    let looked = !matches!(began, Ok(None));
    let mut lines = Vec::new();
    let code = match ended {
        Ok(code @ 0..=1) if looked => code as u8,
        Ok(2) if !looked => 2,
        Ok(code) => {
            let (code, why) = broke(code);
            lines.push(format!("  [FAIL] check.sh did not get to its end: {why}"));
            code
        }
        Err(error) => {
            lines.push(format!("  {error}"));
            2
        }
    };
    if code != 0 && looked && options.whole() {
        let began = began.ok().flatten().and_then(|said| String::from_utf8(said).ok()).filter(|said| !said.is_empty());
        if let Err(error) = proofs::runs::failed(root, began.as_deref()) {
            lines.push(format!("  [WARN] the pass that was kept before could not be taken away: {error}"));
        }
    }
    if options.quiet {
        let log = fs::read(folder.0.join(LOG)).map_err(|e| Trouble::Other(format!("check.sh: cannot read the output: {e}")))?;
        let mut log = String::from_utf8_lossy(&log).into_owned();
        lines.iter().for_each(|line| log.push_str(&format!("{line}\n")));
        lines = quiet::shown(&log, code, options.group.as_deref());
    }
    lines.iter().for_each(|line| say(line));
    Ok(code)
}

/// The exit of a run that somebody or something ended, and what to say of it.
fn broke(code: i32) -> (u8, String) {
    match code {
        125 => (125, "it was over its memory or its CPU".into()),
        // A signal: of the shells, or as the turn of another run gives it.
        129..=192 => (code as u8, format!("signal {} ended it", code - 128)),
        ..0 => ((128 - code) as u8, format!("signal {} ended it", -code)),
        _ => (1, format!("it broke, exit {code}")),
    }
}

/// The inner run: this program again, with the same words.
fn inside(root: &Path, options: &Options, args: &[String], folder: &Path) -> Found<Launch> {
    let mut argv = vec![env::current_exe()?.into_os_string()];
    argv.extend(["check", "--root"].map(Into::into));
    argv.push(root.into());
    argv.push("--inside".into());
    argv.push(folder.into());
    argv.extend(options::without_root(args).map(|word| path(word).into_os_string()));
    let (stdout, stderr) = if options.quiet {
        let log = File::options().append(true).create_new(true).open(folder.join(LOG))?;
        (log.try_clone()?.into(), log.into())
    } else {
        (Stdio::inherit(), Stdio::inherit())
    };
    Ok(Launch { argv, cwd: Some(root.into()), env: env::vars_os().collect(), stdin: Stdio::inherit(), stdout, stderr })
}

type Section = (&'static str, fn(&Run) -> Found<()>);
/// In the order of the contract. One that ends with an error could not look, and fails.
const SECTIONS: &[Section] = &[
    ("Modules", sections::modules),
    (PROJECT.0, PROJECT.1),
    ("Adapter Consistency", sections::adapters),
    ("Adapter Hygiene", sections::hygiene),
    ("Feature List Validation", content::features),
    ("SDD Workflow Contract", content::workflow),
    ("Progress Files", sections::progress),
    ("Sub-Agents", content::agents),
    ("Subagent Consistency", content::orphans),
    ("Init Validation", content::init),
    ("SDD Infrastructure", sections::infrastructure),
    ("Hooks Validation", sections::hooks),
    ("Steering Validation", content::steering),
    ("CLI Adapter Tests", sections::suites),
];
const PROJECT: Section = ("Project Checks", sections::project);

fn inner(root: &Path, options: &Options, folder: &Path, running: &str) -> Found<u8> {
    if !turns::within(env::var_os(limits::SESSION).as_deref())? {
        return wrong("check.sh: --inside is only for the run that check.sh starts");
    }
    let (start, clock) = (SystemTime::now(), Instant::now());
    let began = if options.whole() { Some(proofs::runs::began(root, running)) } else { None };
    if let Some(Err(stop @ Trouble::Stopped(_))) = began {
        return Err(stop);
    }
    let told = began.as_ref().and_then(|began| began.as_deref().ok()).unwrap_or_default();
    // Who watches needs it to take the pass away: without it this run does not begin.
    fs::write(folder.join(BEGAN), told).map_err(|e| Trouble::Other(format!("check.sh: cannot keep how it began: {e}")))?;
    let run = Run::new(root, options, Arc::new(Pass::new(root, began)));
    let asked = if options.group.is_some() { &[PROJECT] } else { SECTIONS };
    for (title, look) in asked {
        turns::proceed()?;
        run.section(title);
        // G2: what breaks in one does not hide the next ones.
        match catch_unwind(AssertUnwindSafe(|| look(&run))) {
            Ok(Ok(())) => (),
            Ok(Err(stop @ Trouble::Stopped(_))) => return Err(stop),
            Ok(Err(error)) => run.fail(&format!("{title} could not be looked at: {error}")),
            Err(_) => run.fail(&format!("{title} could not be looked at: it broke")),
        }
    }
    turns::proceed()?;
    if let Some(group) = &options.group {
        run.warn(&format!("partial run: only group {group} and what it needs; it delivers nothing, ./check.sh does"));
        return Ok(run.code());
    }
    let code = result(root, options, &run, running);
    // Neither of these changes the result.
    let log = options.quiet.then(|| folder.join(LOG));
    let _ = catch_unwind(AssertUnwindSafe(|| {
        let mode = if options.mode == "all" { "full" } else { options.mode };
        insight::checks_finished(root, code, clock.elapsed().as_secs() as i64, mode, options.fresh, log.as_deref());
        if let Some(note) = insight::record_tests(root, start)
            && !options.quiet
        {
            run.info(&note);
        }
    }));
    let _ = io::stdout().flush();
    Ok(code)
}

fn result(root: &Path, options: &Options, run: &Run, running: &str) -> u8 {
    run.section("Result");
    let code = run.code();
    run.line(if code == 0 {
        "All checks passed: environment ready"
    } else {
        "Some checks failed: resolve them before continuing"
    });
    // With only the suites of some zones it is no full run.
    let zones = env::var_os("SMFF_ZONES").is_some_and(|zones| !zones.is_empty());
    let why = match (&options.only, &run.pass.began) {
        (Some(only), _) => format!("{only} leaves checks out"),
        // A failure has taken its pass away.
        _ if code != 0 => String::new(),
        (None, Some(Ok(began))) => {
            proofs::runs::passed(root, running, began, options.full && !zones).unwrap_or_else(|error| error.to_string())
        }
        (None, Some(Err(error))) => error.to_string(),
        (None, None) => String::new(),
    };
    if !why.is_empty() {
        run.warn(&format!("this run does not count as a proof: {why}"));
    }
    code
}

/// The words of a path in a line.
fn named(place: &Path) -> String {
    from_os(place.as_os_str())
}
