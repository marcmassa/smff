//! Private handshake for a worker which replaces itself with the check.
use std::collections::hash_map::RandomState;
use std::env;
use std::ffi::OsStr;
use std::fs::{OpenOptions, remove_file};
use std::hash::BuildHasher;
use std::io::{self, Read, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{FileTypeExt, MetadataExt, OpenOptionsExt};
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::{Child, Command, id};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::process::ended;
use base::text::{from_os, path};
use kernel::safe_fs::{Kind, Name, list};
use kernel::{look, python::os_error};
use rustix::fs::{Access, CWD, Mode, OFlags, access, mkfifoat};
use rustix::io::Errno;
use rustix::process::{self, Pid};

use super::{FLAGS, WORKER, clean, proceed};
use crate::{Launch, limits};

const CHANNEL: &str = "_SMFF_CHANNEL";
const KEY: &str = "_SMFF_KEY";

fn prepare(mut cmd: Command, launch: Launch) -> Command {
    if let Some(dir) = launch.cwd {
        cmd.current_dir(dir);
    }
    cmd.env_clear().envs(launch.env).stdin(launch.stdin).stdout(launch.stdout).stderr(launch.stderr);
    cmd
}

pub fn nonce() -> String {
    format!("{:016x}{:016x}", RandomState::new().hash_one(0), RandomState::new().hash_one(1))
}

pub fn spawn_session(launch: Launch) -> Found<Child> {
    start(launch, proceed, false)
}

/// A stack's down must survive cleanup of the interrupted runner's session.
/// Only the stop polls change. The worker still proves its identity and session.
pub(crate) fn spawn_cleanup(launch: Launch) -> Found<Child> {
    start(launch, || Ok(()), false)
}

/// After authorizing exec, hand an interruption to the planned supervisor.
/// Only it knows how to let a planner unwind its checks and stacks.
pub fn spawn_planned(launch: Launch) -> Found<Child> {
    start(launch, proceed, true)
}

// One writer, authenticated separately from the FIFO name. No inheritable descriptor in
// the parent, even during concurrent launches. The worker waits for unlink before exec.
fn start(launch: Launch, check: fn() -> Found<()>, planned: bool) -> Found<Child> {
    check()?;
    let Some(name) = launch.argv.first().cloned() else { return wrong("missing check command") };
    let folder = limits::lock_folder()?;
    discard_stale(&folder, planned)?;
    let channel = folder.join(format!("setsid-{}-{}", id(), nonce()));
    let key = nonce();
    let mut cmd = Command::new(env::current_exe()?);
    cmd.args([WORKER, "setsid"]).args(&launch.argv);
    let mut cmd = prepare(cmd, launch);
    cmd.env(CHANNEL, &channel).env(KEY, &key);
    let failed = |e: io::Error| os_error(&e, Path::new(&name));
    let channel_error = |e: io::Error| os_error(&e, &folder);
    mkfifoat(CWD, &channel, Mode::RUSR | Mode::WUSR).map_err(|e| channel_error(e.into()))?;
    let mut child = None;
    let mut connected = false;
    let result = (|| {
        let mut reader = OpenOptions::new().read(true).custom_flags(FLAGS).open(&channel).map_err(channel_error)?;
        child = Some(cmd.spawn().map_err(failed)?);
        let worker = child.as_ref().unwrap();
        let pid = Pid::from_child(worker);
        // 32-byte nonce, ready byte, optional exec errno. Reject any extra byte.
        let mut data = [0; 38];
        let mut n = 0;
        let start = Instant::now();
        while start.elapsed() < Duration::from_secs(5) {
            if !planned || !connected {
                check()?;
            }
            match reader.read(&mut data[n..]) {
                Ok(0) if n > 0 => match &data[..n] {
                    [.., 1] if n == 33 => return Ok(()),
                    [.., a, b, c, d] if n == 37 && data[32] <= 1 => {
                        return Err(failed(io::Error::from_raw_os_error(i32::from_ne_bytes([*a, *b, *c, *d]))));
                    }
                    _ => break,
                },
                Ok(0) if ended(worker)? => break,
                Ok(count) => {
                    n += count;
                    if n >= 32 && !connected {
                        if data[..32] != *key.as_bytes() {
                            break;
                        }
                        if n == 37 && data[32] == 0 {
                            continue;
                        }
                        if n != 32 || process::getsid(Some(pid)) != Ok(pid) {
                            break;
                        }
                        remove_file(&channel).map_err(channel_error)?;
                        connected = true;
                    }
                    if n == data.len() {
                        break;
                    }
                }
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => (),
                Err(e) => return Err(channel_error(e)),
            }
            sleep(Duration::from_millis(1));
        }
        wrong(format!("{}: check-worker handshake failed", name.to_string_lossy()))
    })();
    if let Err(e) = result {
        if let Some(mut child) = child {
            if connected {
                let _ = clean(&mut child, false);
            } else {
                let _ = child.kill();
            }
            child.wait()?;
        }
        // Unlink authorizes exec. Never do it on a refused handshake until the worker is gone.
        if !connected {
            let _ = remove_file(channel);
        }
        return Err(e);
    }
    Ok(child.unwrap())
}

pub fn session(argv: &[String]) -> Found<u8> {
    let (Some((program, args)), Some(channel), Ok(key)) = (argv.split_first(), env::var_os(CHANNEL), env::var(KEY)) else {
        return wrong("no check-worker channel");
    };
    let Some(parent) = owner(Path::new(&channel), "setsid-") else { return wrong("invalid check-worker channel") };
    let mut pipe = OpenOptions::new().write(true).custom_flags(FLAGS).open(channel)?;
    if !pipe.metadata()?.file_type().is_fifo() || key.len() != 32 {
        return wrong("invalid check-worker channel");
    }
    if let Err(e) = process::setsid() {
        pipe.write_all(&[key.as_bytes(), &[0], &e.raw_os_error().to_ne_bytes()].concat())?;
        return Ok(2);
    }
    pipe.write_all(key.as_bytes())?;
    let start = Instant::now();
    while pipe.metadata()?.nlink() != 0 {
        if start.elapsed() >= Duration::from_secs(5) {
            return wrong("check-worker channel still linked");
        }
        sleep(Duration::from_millis(1));
    }
    // A later supervisor can unlink a dead parent's FIFO. That is never permission to start.
    if process::getppid() != Some(parent) {
        return wrong("check-worker lost its supervisor");
    }
    pipe.write_all(&[1])?;
    let error = match checked(path(program).as_os_str(), None, env::var_os("PATH").as_deref()) {
        Ok(mut cmd) => cmd.args(args.iter().map(|s| path(s))).env_remove(CHANNEL).env_remove(KEY).exec(),
        Err(e) => e,
    };
    pipe.write_all(&error.raw_os_error().unwrap_or(5).to_ne_bytes())?;
    Ok(2)
}

fn owner(channel: &Path, prefix: &str) -> Option<Pid> {
    let (pid, token) = channel.file_name()?.to_str()?.strip_prefix(prefix)?.split_once('-')?;
    if token.len() != 32 || !token.bytes().all(|b| b.is_ascii_hexdigit()) || !pid.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    Pid::from_raw(pid.parse().ok()?)
}

// A live PID, including a reused one, always wins. A future sweep can try again.
fn discard_stale(folder: &Path, planned: bool) -> Found<()> {
    let (Some(root), Some(name)) = (folder.parent(), folder.file_name()) else {
        return wrong(format!("invalid check lock directory: {}", folder.display()));
    };
    let entries = list(root, &Name::new(&from_os(name))?).map_err(|e| Trouble::Other(format!("{}: {e}", folder.display())))?;
    for (name, kind) in entries {
        let path = folder.join(path(&name));
        let notes = planned && kind == Kind::File;
        if (notes || kind == Kind::Other)
            && let Some(pid) = owner(&path, if notes { "groups-" } else { "setsid-" })
            && process::test_kill_process(pid) == Err(Errno::SRCH)
            && look::entry(&path)?.is_some_and(|m| {
                (if notes { m.is_file() } else { m.file_type().is_fifo() }) && m.uid() == process::getuid().as_raw()
            })
        {
            // Concurrent sweepers may already have removed it.
            let _ = remove_file(path);
        }
    }
    Ok(())
}

pub(super) fn nested(launch: Launch) -> Found<Child> {
    spawn_check(launch, false)
}

pub fn spawn_check(launch: Launch, own_group: bool) -> Found<Child> {
    let Some(name) = launch.argv.first().cloned() else { return wrong("missing check command") };
    let failed = |e: io::Error| os_error(&e, Path::new(&name));
    let search = launch.env.get(OsStr::new("PATH")).map(|v| v.as_os_str());
    let mut cmd = checked(&name, launch.cwd.as_deref(), search).map_err(failed)?;
    cmd.args(&launch.argv[1..]);
    if own_group {
        cmd.process_group(0);
    }
    prepare(cmd, launch).spawn().map_err(failed)
}

// Both spawn and exec can invoke /bin/sh on ENOEXEC. Resolve the executable under
// the child's cwd and PATH, check its header and give Command that specific path.
fn checked(program: &OsStr, cwd: Option<&Path>, search: Option<&OsStr>) -> io::Result<Command> {
    let direct = program.as_encoded_bytes().contains(&b'/');
    // musl returns ENOEXEC directly, but its PATH search stops there too.
    if direct && cfg!(target_env = "musl") {
        return Ok(Command::new(program));
    }
    let cwd = cwd.unwrap_or(Path::new("."));
    let candidate = |name: &Path| -> io::Result<Command> {
        let file = cwd.join(name);
        access(&file, Access::EXEC_OK)?;
        check_header(&file, (!direct).then_some(cwd))?;
        let mut cmd = Command::new(name);
        cmd.arg0(program);
        Ok(cmd)
    };
    if direct {
        return candidate(Path::new(program));
    }
    let mut error = io::Error::from(Errno::NOENT);
    for dir in env::split_paths(search.unwrap_or(OsStr::new("/bin:/usr/bin"))) {
        let dir = if dir.as_os_str().is_empty() { Path::new(".") } else { &dir };
        match candidate(&dir.join(program)) {
            Ok(cmd) => return Ok(cmd),
            // Python keeps the first error other than a missing path. If
            // every path was missing, it reports the last lookup's errno.
            Err(e) if matches!(error.kind(), io::ErrorKind::NotFound | io::ErrorKind::NotADirectory) => error = e,
            Err(_) => (),
        }
    }
    Err(error)
}

// Darwin needs a newline in the first 512 bytes. Linux's binfmt_script
// also accepts a complete interpreter name in its zero-padded 256 bytes,
// even if the arguments were truncated.
fn interpreter(header: &[u8], linux: bool) -> Option<&OsStr> {
    let line = header.strip_prefix(b"#!")?;
    if !linux && !line.contains(&b'\n') {
        return None;
    }
    let start = line.iter().position(|b| !matches!(b, b' ' | b'\t'))?;
    let name = &line[start..];
    let end = name.iter().position(|b| matches!(b, b' ' | b'\t' | b'\n' | 0))?;
    (end > 0).then(|| OsStr::from_bytes(&name[..end]))
}

fn check_header(file: &Path, search_from: Option<&Path>) -> io::Result<()> {
    let flags = (OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
    let mut executable = match OpenOptions::new().read(true).custom_flags(flags).open(file) {
        // Execute permission is independent of permission to inspect the header.
        Err(e) if e.kind() == io::ErrorKind::PermissionDenied => return Ok(()),
        result => result?,
    };
    let metadata = executable.metadata()?;
    if !metadata.is_file() {
        return Err(Errno::ACCESS.into());
    }
    const LINUX: bool = cfg!(target_os = "linux");
    let mut header = [0; if LINUX { 256 } else { 512 }];
    let size = metadata.len().min(header.len() as u64) as usize;
    executable.read_exact(&mut header[..size])?;
    if let Some(name) = interpreter(&header, LINUX) {
        // A missing interpreter must not hide a later executable on PATH.
        // A relative interpreter is resolved from the child's working directory.
        if let Some(cwd) = search_from {
            access(cwd.join(name), Access::EXEC_OK)?;
        }
        return Ok(());
    }
    let magic: [u8; 4] = header[..4].try_into().unwrap();
    // Mach-O includes universal binaries in either byte order.
    let native = |n| matches!(n, 0xfeedface_u32 | 0xfeedfacf | 0xcafebabe | 0xcafebabf);
    if LINUX && &magic == b"\x7fELF"
        || cfg!(target_os = "macos") && (native(u32::from_be_bytes(magic)) || native(u32::from_le_bytes(magic)))
    {
        return Ok(());
    }
    #[cfg(target_os = "linux")]
    if binfmt::registered(Path::new("/proc/sys/fs"), file, &header) {
        return Ok(());
    }
    Err(Errno::NOEXEC.into())
}

// Before refusing an unfamiliar header, check the kernel's enabled
// extension and masked-magic registrations.
#[cfg(any(test, target_os = "linux"))]
mod binfmt {
    use super::*;

    fn record(file: &Path) -> Option<String> {
        // procfs reports length zero even for nonempty records. Bound the
        // actual read and never follow a link or block on a FIFO.
        let opened = OpenOptions::new().read(true).custom_flags(FLAGS).open(file).ok()?;
        if !opened.metadata().ok()?.is_file() {
            return None;
        }
        let mut bytes = Vec::new();
        opened.take(4097).read_to_end(&mut bytes).ok()?;
        (bytes.len() <= 4096).then(|| base::text::from_system(&bytes))
    }

    fn hex(field: &str) -> Option<Vec<u8>> {
        if field.is_empty() || !field.len().is_multiple_of(2) || !field.is_ascii() {
            return None;
        }
        (0..field.len()).step_by(2).map(|i| u8::from_str_radix(&field[i..i + 2], 16).ok()).collect()
    }

    fn accepts(rule: &str, file: &Path, header: &[u8]) -> Option<bool> {
        if rule.lines().next() != Some("enabled") {
            return Some(false);
        }
        let field = |key: &str| rule.lines().find_map(|line| line.strip_prefix(key));
        if let Some(extension) = field("extension .") {
            return Some(from_os(file.file_name()?).rsplit_once('.').is_some_and(|(_, ext)| ext == extension));
        }
        let offset: usize = field("offset ")?.parse().ok()?;
        let magic = hex(field("magic ")?)?;
        let bytes = header.get(offset..)?.get(..magic.len())?;
        let Some(mask) = field("mask ") else { return Some(bytes == magic) };
        let mask = hex(mask)?;
        Some(mask.len() == magic.len() && bytes.iter().zip(magic).zip(mask).all(|((&b, m), bits)| (b ^ m) & bits == 0))
    }

    pub(super) fn registered(root: &Path, file: &Path, header: &[u8]) -> bool {
        let dir = root.join("binfmt_misc");
        if record(&dir.join("status")).as_deref() != Some("enabled\n") {
            return false;
        }
        let Ok(entries) = list(root, &Name::new("binfmt_misc").unwrap()) else { return false };
        entries.into_iter().any(|(name, kind)| {
            kind == Kind::File
                && !matches!(name.as_str(), "status" | "register")
                && record(&dir.join(path(&name))).and_then(|rule| accepts(&rule, file, header)) == Some(true)
        })
    }
}

/// Whether this run is inside of another one, which has the turn, the limits and the session. Not if that one is gone.
pub fn within(session: Option<&OsStr>) -> Found<bool> {
    let Some(said) = session.filter(|s| !s.is_empty()) else { return Ok(false) };
    let number = said.to_str().filter(|s| s.bytes().all(|b| b.is_ascii_digit()));
    let gone = |s: &str| s.parse().ok().and_then(Pid::from_raw).is_none_or(|p| process::test_kill_process(p) == Err(Errno::SRCH));
    if number.is_some_and(gone) {
        return wrong(format!("the supervisor of this run is gone: {}={}", limits::SESSION, said.display()));
    }
    Ok(true)
}

#[cfg(test)]
#[path = "../tests/unit/session.rs"]
mod tests;
