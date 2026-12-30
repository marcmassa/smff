//! Where the programs of an order are, and whether they can be trusted: none comes from the project or from a copy of it, which an
//! order can write, also not by a link that passes through them.
use std::ffi::{OsStr, OsString};
use std::io::ErrorKind;
use std::os::fd::OwnedFd;
use std::os::unix::fs::MetadataExt;
use std::os::unix::process::CommandExt;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, words, wrong};
use kernel::git_state::GIT_LOCATION;
use rustix::fs::{Access, OFlags, access, fcntl_setfl};
use rustix::process::{Pid, Signal, kill_process_group};

use crate::MARK;
use crate::changed::times;
use crate::cli::{Cli, Row, Talk};
use crate::copies::{copies, inside, resolved, there};
use crate::guard::take;
use crate::heard::MOST;
use crate::help::plain;
use crate::place::Id;
use crate::record::May;
use crate::{not, sys};

const HELP: Duration = Duration::from_secs(20);
const STEP: Duration = Duration::from_millis(20);
const LINKS: usize = 40;
pub const BEFORE: &str = "it was stopped before it began";
const OURS: [&str; 2] = ["git", "ps"];

// What a session leaves in what it starts, and what would take a command to another project.
// `PATH` is given again, clean.
const LEFT_OUT: &str = "ROOT_DIR HARNESS_VERIFY_DIR HARNESS_AGENT AI_AGENT CLAUDECODE CLAUDE_PID CLAUDE_JOB_DIR CLAUDE_ENV_FILE \
    CLAUDE_PROJECT_DIR CLAUDE_EFFORT CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_EXECPATH \
    CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS CODEX_THREAD_ID CODEX_SHELL CODEX_CI CODEX_SANDBOX \
    CODEX_SANDBOX_NETWORK_DISABLED CODEX_INTERNAL_ORIGINATOR_OVERRIDE PATH";
const LEFT_OUT_ALL: &str = "CLAUDE_CODE_SESSION_ CLAUDE_CODE_CHILD_ CLAUDE_CODE_MESSAGING_ CLAUDE_CODE_BRIDGE_ CODEX_MANAGED_";

fn left_out(name: &OsStr) -> bool {
    LEFT_OUT.split(' ').chain(GIT_LOCATION).any(|one| name == one)
        || LEFT_OUT_ALL.split(' ').any(|one| name.as_encoded_bytes().starts_with(one.as_bytes()))
}

/// Whether a path is in one of these folders, or a link on its way is: who writes there says where it leads.
fn passes(place: &Path, folders: &[PathBuf]) -> Found<bool> {
    let of = |place: &Path| -> Vec<PathBuf> { place.components().rev().map(|part| part.as_os_str().into()).collect() };
    let within = |place: &Path| -> Found<bool> {
        for folder in folders {
            if inside(place, folder)? {
                return Ok(true);
            }
        }
        Ok(false)
    };
    let (mut found, mut left, mut links) = (PathBuf::from("/"), of(place), 0);
    while let Some(part) = left.pop() {
        match part.components().next() {
            Some(Component::ParentDir) => drop(found.pop()),
            Some(Component::Normal(name)) => {
                let next = found.join(name);
                match next.read_link() {
                    Ok(_) if links == LINKS => return not(place, "has too many links"),
                    Ok(to) => {
                        if within(&found)? {
                            return Ok(true);
                        }
                        links += 1;
                        left.extend(of(&to));
                    }
                    Err(error) if error.kind() == ErrorKind::InvalidInput => found = next, // it is no link
                    Err(error) => return wrong(format!("{} cannot be looked at: {}", next.display(), words(&error))),
                }
            }
            Some(Component::RootDir) => found = "/".into(),
            _ => (),
        }
    }
    within(&found)
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Print {
    pub real: PathBuf,
    /// Device, inode, size and `times`.
    pub is: [i128; 5],
}

impl Print {
    pub fn of(place: &Path) -> Found<Self> {
        let Some(said) = there(place)? else { return not(place, "is not there") };
        let [content, file] = times(&said);
        Ok(Self { real: resolved(place), is: [said.dev().into(), said.ino().into(), said.size().into(), content, file] })
    }
}

fn whole(path: &OsStr) -> impl Iterator<Item = PathBuf> {
    std::env::split_paths(path).filter(|one| one.is_absolute()) // an empty one is the folder of now
}

pub struct Programs {
    folders: Vec<PathBuf>,
    given: OsString,
    pub path: OsString,
}

impl Programs {
    /// Runs nothing. Refused when Git or `ps` is only in the project.
    pub fn of(root: &Path) -> Found<Self> {
        if !there(root)?.is_some_and(|root| root.is_dir()) {
            return not(root, "is not a folder");
        }
        Self::among(copies(root)?, std::env::var_os("PATH").unwrap_or_default())
    }

    /// Those of a `PATH` that are out of some folders.
    pub fn among(folders: Vec<PathBuf>, given: OsString) -> Found<Self> {
        // One that is not there, or that cannot be looked at, gives no program.
        let clean: Vec<PathBuf> = whole(&given).filter(|one| matches!(passes(one, &folders), Ok(false))).collect();
        let mut path = std::env::join_paths(clean).map_err(|error| base::error::Trouble::Other(error.to_string()))?;
        if path.is_empty() {
            path = "/dev/null".into();
        }
        let found = Self { folders, given, path };
        for name in OURS {
            found.found(name)?;
        }
        Ok(found)
    }

    /// This same command with a clean `PATH`, to take its place; None when it has it already. A process cannot change its own, by which
    /// Git and `ps` are found: none of them runs before this is asked.
    pub fn again(&self) -> Found<Option<Command>> {
        if self.given == self.path {
            return Ok(None);
        }
        let mut command = Command::new(std::env::current_exe()?);
        command.args(std::env::args_os().skip(1)).env("PATH", &self.path);
        Ok(Some(command))
    }

    /// A program of `PATH`; an error when it is in the project.
    pub fn found(&self, name: &str) -> Found<Option<PathBuf>> {
        let find = |path: &OsStr| -> Found<Option<PathBuf>> {
            for one in whole(path).map(|folder| folder.join(name)) {
                if there(&one)?.is_some_and(|said| !said.is_dir()) && access(&one, Access::EXEC_OK).is_ok() {
                    return Ok(Some(one));
                }
            }
            Ok(None)
        };
        let clean = find(&self.path)?;
        let named = match &clean {
            Some(found) => Some(found.clone()),
            None => find(&self.given)?,
        };
        match named {
            Some(there) if passes(&there, &self.folders)? => wrong(format!(
                "{name} is installed at {}, inside the project, which could change it. Install it out of the project",
                there.display()
            )),
            _ => Ok(clean),
        }
    }

    pub fn environment(&self, id: &str) -> Vec<(OsString, OsString)> {
        let kept = std::env::vars_os().filter(|(name, _)| !left_out(name) && name != MARK);
        kept.chain([("PATH".into(), self.path.clone()), (MARK.into(), id.into())]).collect()
    }

    /// A CLI that has all that this permission needs. `new`: the order is of a new feature. `stopped` is asked while its help is read.
    pub fn usable(&self, cli: Cli, may: May, new: bool, stopped: &dyn Fn() -> bool) -> Found<Checked<'_>> {
        let name = cli.as_str();
        let Some(path) = self.found(name)? else {
            return wrong(format!("{name} is not installed: it is in no whole folder of PATH out of the project"));
        };
        let print = Print::of(&path)?;
        let said = self.help(&path, cli.help(), stopped);
        if stopped() {
            return wrong(BEFORE);
        }
        let said = said.or_else(|error| wrong(format!("{} does not start: {error}", path.display())))?;
        let row = cli.row(may, new);
        let lost = cli.lacks(row, &said);
        if !lost.is_empty() {
            return wrong(format!("this version of {name} cannot receive an order: its help does not have {}", lost.join(", ")));
        }
        Ok(Checked { programs: self, cli, row, path, print })
    }

    /// What a CLI says of its options, out of the project; nothing when it fails, is stopped or takes too long. All that it started
    /// ends with it.
    pub fn help(&self, path: &Path, asked: &[&str], stopped: &dyn Fn() -> bool) -> Found<String> {
        let mut command = Command::new(path);
        command.args(asked).current_dir("/").env_clear().envs(self.environment("")).process_group(0);
        let mut child = command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn()?;
        let (mut out, mut said) = (child.stdout.take().map(OwnedFd::from), Vec::new());
        let limit = Instant::now() + HELP;
        let mut follow = || -> Found<bool> {
            if let Some(out) = &out {
                sys(fcntl_setfl(out, OFlags::NONBLOCK))?;
            }
            loop {
                let over = base::process::ended(&child)?; // before the last look at what it said
                drain(&mut out, &mut said);
                if over || stopped() || Instant::now() >= limit {
                    return Ok(over);
                }
                sleep(STEP);
            }
        };
        let over = follow();
        // Until it is collected, its number is of nobody else. The group can be gone.
        let _ = kill_process_group(Pid::from_child(&child), Signal::KILL);
        let well = child.wait()?.success();
        Ok(if over? && well { plain(&String::from_utf8_lossy(&said)) } else { String::new() })
    }
}

/// Takes what is there now, and keeps the first part. One that never stops saying does not keep this here.
fn drain(out: &mut Option<OwnedFd>, said: &mut Vec<u8>) {
    for _ in 0..64 {
        match out.as_ref().map(take) {
            Some(Some(part)) if !part.is_empty() => said.extend_from_slice(&part[..part.len().min(MOST - said.len())]),
            Some(None) => *out = None,
            _ => break,
        }
    }
}

/// A CLI that can be trusted with a permission. Only this gives the command that starts one.
pub struct Checked<'a> {
    programs: &'a Programs,
    cli: Cli,
    row: &'static Row,
    path: PathBuf,
    pub(crate) print: Print,
}

impl Checked<'_> {
    pub fn path(&self) -> &Path {
        &self.path
    }

    /// Refuses a program that is not the one that was checked. To ask just before it starts.
    pub fn same(&self) -> Found<()> {
        if Print::of(&self.path).is_ok_and(|now| now == self.print) && !passes(&self.path, &self.programs.folders)? {
            return Ok(());
        }
        not(&self.path, "changed after it was checked. Send the order again")
    }

    /// The CLI with its permission, its folder and its whole environment. Its input, its outputs and what else it holds are of who
    /// starts it. The text of the order is in no word of it. `last`: the whole path of the file `heard::LAST` of the order.
    pub fn command(&self, id: &Id, root: &Path, talk: Talk, last: &Path) -> Found<Command> {
        self.same()?;
        let mut command = Command::new(&self.path);
        command.args(self.cli.words(self.row, talk, last)?).current_dir(root);
        command.env_clear().envs(self.programs.environment(id.as_str()));
        Ok(command)
    }
}
