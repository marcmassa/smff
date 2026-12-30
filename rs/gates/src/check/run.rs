//! What every section uses: what it says, the pass that a failure takes away, and the commands that it starts.
use std::cell::Cell;
use std::env;
use std::ffi::OsString;
use std::fs::File;
use std::io::{self, BufRead, BufReader, IsTerminal, Write};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::mpsc::{RecvTimeoutError, channel};
use std::sync::{Arc, Once};
use std::thread;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{path, visible};
use checks::limits::Pool;
use checks::{Launch, Simple, turns};
use kernel::{look, optional};
use rustix::fs::{Access, access};

use super::{named, options::Options};

pub const RULE: &str = "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━";
const LOGS: &str = "HARNESS_CHECK_LOG_DIR";
/// How long the end of what a command said is waited for, when something that it started still holds its output.
const TAIL: Duration = Duration::from_secs(5);

/// A line of the output. A reader that went away does not end the run.
pub fn say(line: &str) {
    let _ = writeln!(io::stdout(), "{line}");
}

/// What a whole run can prove. Its first failure takes away the pass that this code had.
pub struct Pass {
    root: PathBuf,
    /// None: a part of the checks, which proves nothing and takes nothing away.
    pub began: Option<Found<String>>,
    taken: Once,
}

impl Pass {
    pub fn new(root: &Path, began: Option<Found<String>>) -> Self {
        Self { root: root.into(), began, taken: Once::new() }
    }

    pub fn failed(&self) {
        let Some(began) = &self.began else { return };
        self.taken.call_once(|| {
            if let Err(error) = proofs::runs::failed(&self.root, began.as_deref().ok()) {
                say(&format!("  [WARN] the pass that was kept before could not be taken away: {error}"));
            }
        });
    }
}

pub struct Run<'a> {
    pub root: &'a Path,
    pub options: &'a Options,
    pub pass: Arc<Pass>,
    failed: Cell<bool>,
    colours: bool,
}

impl<'a> Run<'a> {
    pub fn new(root: &'a Path, options: &'a Options, pass: Arc<Pass>) -> Self {
        let colours = !options.plain && !options.quiet && io::stdout().is_terminal();
        Self { root, options, pass, failed: Cell::new(false), colours }
    }

    pub fn code(&self) -> u8 {
        self.failed.get().into()
    }

    fn colour(&self, number: u8, text: &str) -> String {
        if self.colours { format!("\x1b[{number}m{text}\x1b[0m") } else { text.into() }
    }

    pub fn section(&self, title: &str) {
        let rule = self.colour(1, RULE);
        say(&format!("\n{rule}\n{}\n{rule}", self.colour(1, &format!("  {title}"))));
    }

    /// A line without a mark, or below one.
    pub fn line(&self, text: &str) {
        say(&format!("  {}", visible(text, true)));
    }

    fn mark(&self, colour: u8, mark: &str, text: &str) {
        say(&format!("  {}", self.colour(colour, &format!("[{mark}] {}", visible(text, true)))));
    }

    pub fn pass(&self, text: &str) {
        self.mark(32, "PASS", text);
    }

    pub fn warn(&self, text: &str) {
        self.mark(33, "WARN", text);
    }

    pub fn info(&self, text: &str) {
        self.mark(34, "INFO", text);
    }

    pub fn skip(&self, text: &str) {
        self.mark(34, "SKIP", text);
    }

    /// The pass goes first: who stops the run while this is printed leaves none.
    pub fn fail(&self, text: &str) {
        self.failed.set(true);
        self.pass.failed();
        self.mark(31, "FAIL", text);
    }

    /// Say it as passed, unless something of this section failed: then `failures` have said why.
    pub fn all(&self, failures: &[String], well: &str) {
        failures.iter().for_each(|one| self.fail(one));
        if failures.is_empty() {
            self.pass(well);
        }
    }

    /// For the lists of what a project may have or not: only what is not there is a warning.
    pub fn wanted(&self, name: &str) -> bool {
        match is_there(self.root, name) {
            Ok(true) => {
                self.pass(&format!("Exists {name}"));
                return true;
            }
            Ok(false) => self.warn(&format!("Missing {name}")),
            Err(error) => self.fail(&error.to_string()),
        }
        false
    }

    /// The manifest; an error when it is not there or is not an object.
    pub fn manifest(&self) -> Found<Value> {
        if !is_there(self.root, optional::MANIFEST)? {
            return wrong(format!("{} is missing", optional::MANIFEST));
        }
        optional::manifest(self.root)
    }

    /// Another command of this program. It is apart, so if it is killed or breaks, that is an exit code.
    pub fn command(&self, words: &[&str], more: Vec<OsString>) -> Found<Option<String>> {
        let mut argv = vec![env::current_exe()?.into_os_string()];
        argv.extend(words.iter().map(Into::into));
        argv.extend(["--root".into(), self.root.into()]);
        argv.extend(more);
        self.ran(argv)
    }

    /// Runs it, and passes on what it says as it comes. It gives why it did not end well, or None.
    pub fn ran(&self, argv: Vec<OsString>) -> Found<Option<String>> {
        let (reader, writer) = io::pipe()?;
        let (tell, heard) = channel::<()>();
        let pass = Arc::clone(&self.pass);
        // Not a scope: something that the command left behind may hold the output for ever.
        thread::spawn(move || {
            let _tell = tell;
            let mut reader = BufReader::new(reader);
            let mut line = Vec::new();
            while reader.read_until(b'\n', &mut line).is_ok_and(|read| read > 0) {
                if tells_a_failure(&String::from_utf8_lossy(&line)) {
                    pass.failed();
                }
                let _ = io::stdout().write_all(&line);
                line.clear();
            }
        });
        let mut environment: checks::run::Environment = env::vars_os().collect();
        // A check that runs `check.sh` inside must not write there.
        environment.remove(std::ffi::OsStr::new(LOGS));
        let launch = Launch {
            argv,
            cwd: Some(self.root.into()),
            env: environment,
            stdin: Stdio::inherit(),
            stdout: writer.try_clone()?.into(),
            stderr: writer.into(),
        };
        let simple = Simple { worktree: self.root, planner: pace::planner };
        let ended = turns::run(launch, None, false, Pool::Checks, &simple);
        if heard.recv_timeout(TAIL) == Err(RecvTimeoutError::Timeout) {
            self.warn("something that this command started is still running, and holds its output");
        }
        Ok(match ended? {
            0 => None,
            code @ ..0 => Some(format!("signal {} ended it", -code)),
            code => Some(format!("exit {code}")),
        })
    }
}

/// The folder of the logs, for the project checks alone.
pub fn logs() -> Option<OsString> {
    env::var_os(LOGS).filter(|place| !place.is_empty())
}

/// A required check or a suite that failed, before its command ends. It has to be sure: a pass that is taken away and kept again no
/// longer says that it was a full one.
fn tells_a_failure(line: &str) -> bool {
    line.starts_with("[FAIL] ") && line.contains(" (required): ")
        || line.starts_with("  test_") && line.contains(" ended with ") && !line.contains(" ended with 0 ")
}

/// G1: whether a file is there. Only what does not exist is missing. A broken link, a folder or a file that cannot be read is an
/// error, which fails.
pub fn is_there(root: &Path, name: &str) -> Found<bool> {
    let place = root.join(path(name));
    if look::entry(&place)?.is_none() {
        return Ok(false);
    }
    let why = match look::seen(&place)? {
        None => "is a link to something that is not there".into(),
        Some(found) if !found.is_file() => "is not a file".into(),
        Some(_) => match File::open(&place) {
            Ok(_) => return Ok(true),
            Err(error) => format!("cannot be read: {}", base::error::words(&error)),
        },
    };
    wrong(format!("{name} {why}"))
}

pub fn runs(place: &Path) -> bool {
    access(place, Access::EXEC_OK).is_ok()
}

/// The text of a file that has to be there.
pub fn text(root: &Path, name: &str) -> Found<String> {
    if !is_there(root, name)? {
        return wrong(format!("{name} is not there"));
    }
    let of = |error: Trouble| Trouble::Other(format!("{name}: {error}"));
    let said = look::read(&root.join(path(name)), base::files::LIST).map_err(of)?;
    kernel::python::utf8(said.unwrap_or_default()).map_err(of)
}

/// The objects of a list of the manifest; none when it does not have it.
pub fn objects<'a>(manifest: &'a Value, name: &str) -> Found<&'a [Value]> {
    let list = match manifest.get(name) {
        None => return Ok(&[]),
        Some(value) => value.list(),
    };
    match list {
        Some(list) if list.iter().all(|one| one.dict().is_some()) => Ok(list),
        _ => wrong(format!("{name} in {} is not a list of objects", named(Path::new(optional::MANIFEST)))),
    }
}
