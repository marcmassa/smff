//! One lock on the directory serializes both languages. A second lock, on the published inode,
//! lets panels and pruners see a waiter even after the directory lock has been released.
use std::collections::BTreeSet;
use std::fs::File;
use std::io::{self, Read, Write};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::files::mark_of;
use kernel::{git_state, look};
use rustix::fs::{self, AtFlags, Dir, FileType, FlockOperation, Mode, OFlags, RenameFlags};
use rustix::io::Errno;

use super::{LIMIT, markdown};

const KEEP: usize = 50;
const WRITING: &str = ".writing";
const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC).union(OFlags::NONBLOCK);
const FOLDER: OFlags = OPEN.union(OFlags::RDONLY).union(OFlags::DIRECTORY);

fn valid(id: &str) -> bool {
    let Some((stamp, slug)) = id.split_once('-') else { return false };
    stamp.len() == 13
        && stamp.bytes().all(|b| b.is_ascii_digit())
        && (1..=60).contains(&slug.len())
        && slug.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

pub(super) fn check_id(id: &str) -> Found<()> {
    if valid(id) { Ok(()) } else { wrong("that is not the identifier of a report") }
}

fn directory(path: &Path) -> Found<File> {
    let mut folder = fs::open(".", FOLDER, Mode::empty()).map_err(io::Error::from)?;
    for part in path.components() {
        folder = fs::openat(&folder, part.as_os_str(), FOLDER, Mode::empty())
            .map_err(|e| kernel::python::os_error(&e.into(), path))?;
    }
    Ok(folder.into())
}

#[derive(Clone, Copy)]
enum Access<'a> {
    Leave,
    Answer,
    Read(Option<&'a File>),
}

fn private(parent: &File, name: &str, access: Access<'_>) -> Found<File> {
    let mode = Mode::from_raw_mode(0o700);
    if matches!(access, Access::Leave) {
        match fs::mkdirat(parent, name, mode) {
            Ok(()) | Err(Errno::EXIST) => (),
            Err(e) => return wrong(format!("cannot make {name}: {e}")),
        }
    }
    let folder = File::from(
        fs::openat(parent, name, FOLDER, Mode::empty()).map_err(|e| kernel::python::os_error(&e.into(), Path::new(name)))?,
    );
    let meta = folder.metadata()?;
    if meta.uid() != rustix::process::getuid().as_raw() {
        return wrong(format!("the {name} folder is owned by someone else"));
    }
    if !matches!(access, Access::Read(_)) && meta.mode() & 0o777 != 0o700 {
        fs::fchmod(&folder, mode).map_err(io::Error::from)?;
    }
    Ok(folder)
}

fn open(folder: &File, name: &Path) -> Found<Option<File>> {
    let fd = match fs::openat(folder, name, OPEN | OFlags::RDONLY | OFlags::NOCTTY, Mode::empty()) {
        Err(Errno::NOENT) => return Ok(None),
        Err(e) => return Err(kernel::python::os_error(&e.into(), name)),
        Ok(fd) => File::from(fd),
    };
    let meta = fd.metadata()?;
    if !meta.is_file() {
        return wrong(format!("{} is not a regular file", name.display()));
    }
    if meta.nlink() != 1 {
        return wrong(format!("{} has another link", name.display()));
    }
    Ok(Some(fd))
}

fn bytes(file: &File, name: &str) -> Found<Vec<u8>> {
    let before = file.metadata()?;
    let mut buf = Vec::new();
    file.take(LIMIT as u64 + 1).read_to_end(&mut buf)?;
    if buf.len() > LIMIT {
        return wrong(format!("{name} exceeds 512 KB"));
    }
    if mark_of(&before) != mark_of(&file.metadata()?) || before.len() != buf.len() as u64 {
        return wrong(format!("{name} changed while reading"));
    }
    Ok(buf)
}

pub(super) fn source(path: &Path) -> Found<Vec<u8>> {
    let Some((parent, name)) = path.parent().zip(path.file_name()) else { return wrong("expected a Markdown file") };
    // The folder can be reached by a link, as /tmp in macOS. The file is none.
    let parent = if parent.as_os_str().is_empty() { Path::new(".") } else { parent }.canonicalize()?;
    let Some(file) = open(&directory(&parent)?, name.as_ref())? else { return wrong("the report source does not exist") };
    bytes(&file, "report source")
}

pub(super) struct Reports {
    base: PathBuf,
    parent: &'static str,
}

impl Reports {
    pub fn at(root: &Path) -> Found<Self> {
        let root = &root.canonicalize()?;
        // common_folder resolves Git's answer. Refuse a redirected .git before Git can resolve it.
        for ancestor in std::path::absolute(root)?.ancestors() {
            if let Some(entry) = look::entry(&ancestor.join(".git"))? {
                if entry.is_symlink() {
                    return wrong("the Git folder must not be a link");
                }
                break;
            }
        }
        Ok(match git_state::common_folder(root)? {
            Some(base) => Self { base, parent: "smff" },
            None => Self { base: root.into(), parent: ".harness" },
        })
    }

    pub fn path(&self, id: &str) -> PathBuf {
        self.base.join(self.parent).join("reports").join(format!("{id}.md"))
    }

    fn locked(&self, access: Access<'_>) -> Found<File> {
        let parent = private(&directory(&self.base)?, self.parent, access)?;
        let folder = private(&parent, "reports", access)?;
        let polling = matches!(access, Access::Read(Some(_)));
        let deadline = Instant::now() + Duration::from_secs(2);
        loop {
            match fs::flock(&folder, FlockOperation::NonBlockingLockExclusive) {
                Ok(()) => return Ok(folder),
                Err(Errno::WOULDBLOCK) if !polling && Instant::now() < deadline => std::thread::sleep(Duration::from_millis(10)),
                Err(Errno::WOULDBLOCK) => return Err(Trouble::Late("another program is writing a report. Try again".into())),
                Err(e) => return wrong(format!("cannot lock the reports folder: {e}")),
            }
        }
    }

    pub fn leave(&self, doc: &markdown::Document, wait: bool) -> Found<(String, Option<File>)> {
        let folder = self.locked(Access::Leave)?;
        let (id, old) = names(&folder, &doc.slug)?;
        let held = publish(&folder, &format!("{id}.md"), &doc.text, wait)?;
        for other in old.iter().rev().skip(KEEP - 1) {
            let _ = prune(&folder, other); // it is published already
        }
        Ok((id, held))
    }

    fn beside(&self, id: &str, access: Access<'_>) -> Found<(File, File)> {
        let absent = || Trouble::Other(format!("there is no report at {}", self.path(id).display()));
        let folder = match self.locked(access) {
            Err(Trouble::Missing(_)) => return Err(absent()),
            result => result?,
        };
        let report = open(&folder, Path::new(&format!("{id}.md")))?.ok_or_else(absent)?;
        if let Access::Read(Some(held)) = access {
            let (before, now) = (held.metadata()?, report.metadata()?);
            if before.dev() != now.dev() || before.ino() != now.ino() {
                return wrong(format!("report {id} was replaced"));
            }
        }
        Ok((folder, report))
    }

    pub fn read(&self, id: &str, held: Option<&File>) -> Found<Option<String>> {
        let (folder, report) = self.beside(id, Access::Read(held))?;
        if held.is_none() {
            markdown::nonempty(&bytes(&report, id)?, "report")?;
        }
        let name = format!("{id}.answer.md");
        let Some(file) = open(&folder, Path::new(&name))? else { return Ok(None) };
        let data = bytes(&file, &name)?;
        Ok(Some(markdown::answer(&data)?.into()))
    }

    pub fn answer(&self, id: &str, text: &str) -> Found<()> {
        let (folder, report) = self.beside(id, Access::Answer)?;
        let data = bytes(&report, id)?;
        if !markdown::asks(markdown::nonempty(&data, "report")?) {
            return wrong(format!("the report {id} has no question"));
        }
        let name = format!("{id}.answer.md");
        if kind(&folder, &name)?.is_some() {
            return wrong(format!("the report {id} already has an answer"));
        }
        publish(&folder, &name, text, false)?;
        Ok(())
    }
}

fn kind(folder: &File, name: &str) -> Found<Option<FileType>> {
    match fs::statat(folder, name, AtFlags::SYMLINK_NOFOLLOW) {
        Ok(stat) => Ok(Some(FileType::from_raw_mode(stat.st_mode))),
        Err(Errno::NOENT) => Ok(None),
        Err(e) => wrong(format!("cannot inspect {name}: {e}")),
    }
}

/// Reserve a whole millisecond, including those taken by an orphaned answer. Always keep the new report
/// even after a clock correction. Only regular files with report names count towards retention.
fn names(folder: &File, slug: &str) -> Found<(String, Vec<String>)> {
    let mut used = BTreeSet::new();
    let mut old = Vec::new();
    for item in Dir::read_from(folder).map_err(io::Error::from)? {
        let entry = item.map_err(io::Error::from)?;
        let Ok(name) = entry.file_name().to_str() else { continue };
        if let Some(stamp) = name.get(..13).and_then(|s| s.parse::<u128>().ok()) {
            used.insert(stamp);
        }
        if let Some(id) = name.strip_suffix(".md").filter(|s| valid(s))
            && kind(folder, name)? == Some(FileType::RegularFile)
        {
            old.push(id.to_owned());
        }
    }
    old.sort_unstable();
    let mut stamp =
        SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_| Trouble::Other("clock before 1970".into()))?.as_millis();
    while used.contains(&stamp) {
        stamp += 1;
    }
    let id = format!("{stamp:013}-{slug}");
    check_id(&id)?;
    Ok((id, old))
}

fn publish(folder: &File, name: &str, text: &str, wait: bool) -> Found<Option<File>> {
    // Nobody else using this protocol can own .writing while we hold the directory.
    match kind(folder, WRITING)? {
        Some(FileType::RegularFile) => fs::unlinkat(folder, WRITING, AtFlags::empty()).map_err(io::Error::from)?,
        Some(_) => return wrong(".writing is not a regular file"),
        None => (),
    }
    let mode = Mode::from_raw_mode(0o600);
    let flags = OPEN | OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL;
    let mut file = File::from(fs::openat(folder, WRITING, flags, mode).map_err(io::Error::from)?);
    let mut finish = || -> io::Result<()> {
        fs::fchmod(&file, mode)?;
        file.write_all(text.as_bytes())?;
        fs::fsync(&file)?;
        if wait {
            fs::flock(&file, FlockOperation::NonBlockingLockExclusive)?;
        }
        fs::renameat_with(folder, WRITING, folder, name, RenameFlags::NOREPLACE)?;
        Ok(())
    };
    if let Err(e) = finish() {
        let _ = fs::unlinkat(folder, WRITING, AtFlags::empty());
        return wrong(format!("cannot publish {name}: {e}"));
    }
    Ok(wait.then_some(file))
}

fn prune(folder: &File, id: &str) -> Found<()> {
    let name = format!("{id}.md");
    let Some(report) = open(folder, Path::new(&name))? else { return wrong(format!("report {id} disappeared")) };
    match fs::flock(&report, FlockOperation::NonBlockingLockShared) {
        Ok(()) => (),
        Err(Errno::WOULDBLOCK) => return Ok(()),
        Err(e) => return wrong(format!("cannot check who waits for {id}: {e}")),
    }
    let answer = format!("{id}.answer.md");
    let answered = kind(folder, &answer)? == Some(FileType::RegularFile);
    fs::unlinkat(folder, &name, AtFlags::empty()).map_err(io::Error::from)?;
    if answered {
        fs::unlinkat(folder, &answer, AtFlags::empty()).map_err(io::Error::from)?;
    }
    Ok(())
}
