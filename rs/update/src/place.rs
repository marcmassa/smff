//! Where an export goes. Nothing there is replaced and no link is followed. If something is in the way, nothing is written; if the
//! copy stops, what it wrote is taken away.
use crate::data::*;
use std::fs::File;
use std::io::Write;
use std::os::fd::OwnedFd;
use std::os::unix::fs::MetadataExt;

use base::error::words;
use base::files::real;
use base::text::strip;
use rustix::fs::{
    Access, AtFlags, FlockOperation, Mode, OFlags, access, fchmod, flock, fstat, fstatvfs, ftruncate, mkdir, mkdirat, open,
    openat, rmdir, unlinkat,
};
use rustix::io::{Errno, retry_on_intr};

use crate::build::IGNORE;

const README: &str = "README.md";
const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC);
const FOLDER: OFlags = OPEN.union(OFlags::RDONLY).union(OFlags::DIRECTORY);

/// The folder of an export, without links. It is compared with the source as a folder and not by its name: a disk may not tell
/// upper case from lower case.
pub fn destination(smff: &Path, asked: &str) -> Found<String> {
    let place = real(asked);
    let Some(source) = look::seen(smff)? else { return wrong("the source is not there") };
    for folder in path(&place).ancestors() {
        if look::seen(folder)?.is_some_and(|found| (found.dev(), found.ino()) == (source.dev(), source.ino())) {
            return wrong("the destination must not be inside the source repository");
        }
    }
    let parent = path(&place).parent().map(Path::to_path_buf).unwrap_or_default();
    if !look::seen(&parent)?.is_some_and(|found| found.is_dir()) {
        return refuse!("the folder above {place} does not exist");
    }
    if look::entry(&path(&place))?.is_some_and(|found| !found.is_dir()) {
        return refuse!("{place} is not a folder");
    }
    Ok(place)
}

/// A line of a .gitignore as Git reads it: without its ending, nor the spaces before it that are not escaped.
fn rule(line: &[u8]) -> &[u8] {
    let end = |line: &[u8], byte: u8| line.iter().rposition(|b| *b != byte).map_or(0, |place| place + 1);
    let line = &line[..end(line, b'\r')];
    let cut = end(line, b' ');
    &line[..if cut > 0 && cut < line.len() && line[cut - 1] == b'\\' { cut + 1 } else { cut }]
}

/// What goes at the end of their .gitignore: each rule of ours that it lacks, below the comments of that rule. And how many lines.
fn lacks(theirs: &[u8], ours: &[u8]) -> (Vec<u8>, usize) {
    let text = theirs.strip_prefix(b"\xef\xbb\xbf").unwrap_or(theirs);
    let mut have: BTreeSet<&[u8]> = text.split(|b| *b == b'\n').map(rule).collect();
    let (mut lacks, mut comments) = (Vec::new(), Vec::new());
    for line in ours.split(|b| *b == b'\n').map(rule) {
        if line.is_empty() {
            comments.clear();
        } else if !have.contains(line) {
            comments.push(line);
            if !line.starts_with(b"#") {
                have.insert(line);
                lacks.append(&mut comments);
            }
        }
    }
    let end: &[u8] = if theirs.windows(2).any(|two| two == b"\r\n") { b"\r\n" } else { b"\n" };
    let mut said = if lacks.is_empty() || theirs.is_empty() || theirs.ends_with(b"\n") { Vec::new() } else { end.to_vec() };
    lacks.iter().for_each(|line| said.extend([line, end].concat()));
    (said, lacks.len())
}

fn may(place: &Path, how: Access) -> bool {
    access(place, how).is_ok()
}

/// Why a .gitignore cannot receive the lines that it lacks.
fn refuses_lines(dest: &Path, ours: &[u8]) -> Found<Option<String>> {
    let place = dest.join(IGNORE);
    let why = if !look::entry(&place)?.is_some_and(|found| found.is_file()) {
        Some("a link, or no regular file")
    } else if !may(&place, Access::READ_OK) {
        Some("no permission to read it")
    } else {
        let said = bytes(dest, IGNORE)?.unwrap_or_default();
        if said.contains(&0) {
            Some("not plain text")
        } else {
            let cannot = lacks(&said, ours).1 > 0 && !may(&place, Access::WRITE_OK);
            cannot.then_some("no permission to write in it")
        }
    };
    Ok(why.map(String::from))
}

/// The paths of its submodules: one that nobody has fetched is an empty folder.
fn submodules(dest: &Path) -> Found<Vec<String>> {
    if !look::seen(&dest.join(".gitmodules"))?.is_some_and(|found| found.is_file()) {
        return Ok(Vec::new());
    }
    let said = look::read(&dest.join(".gitmodules"), base::files::LIST)?.unwrap_or_default();
    let said = String::from_utf8_lossy(&said).into_owned();
    let of = |line: &str| Some(strip(strip(line).strip_prefix("path")?.trim_start().strip_prefix('=')?).to_string());
    Ok(said.lines().filter_map(of).collect())
}

/// All that is in the way, each with its reason; and what stays, README.md or .gitignore, with its name there.
fn compare(files: &BTreeMap<String, Piece>, dest: &Path) -> Found<(Vec<String>, BTreeMap<&'static str, String>)> {
    let mut inside: BTreeMap<&str, BTreeMap<&str, bool>> = BTreeMap::new();
    for name in files.keys() {
        let mut start = 0;
        for end in name.match_indices('/').map(|(place, _)| place).chain([name.len()]) {
            let folder = if start == 0 { "" } else { &name[..start - 1] };
            inside.entry(folder).or_default().insert(&name[start..end], end < name.len());
            start = end + 1;
        }
    }
    let submodules = submodules(dest)?;
    let (mut taken, mut stays, mut places) = (Vec::new(), BTreeMap::new(), vec![String::new()]);
    while let Some(place) = places.pop() {
        let here = dest.join(path(&place));
        if !may(&here, Access::READ_OK | Access::WRITE_OK | Access::EXEC_OK) {
            let shown = if place.is_empty() { "." } else { &place };
            taken.push(format!("{shown} (no permission to read and write in it)"));
            continue;
        }
        let there = names(dest, if place.is_empty() { "." } else { &place })?;
        for (ours, is_folder) in inside.get(place.as_str()).into_iter().flatten() {
            let same = there.iter().filter(|name| name.to_lowercase() == ours.to_lowercase());
            let Some(found) = same.clone().find(|name| name == ours).or_else(|| same.clone().next()) else { continue };
            let below = |name: &str| if place.is_empty() { name.to_string() } else { format!("{place}/{name}") };
            let (name, theirs) = (below(ours), here.join(path(found)));
            let Some(info) = look::entry(&theirs)? else { continue };
            let why = if submodules.contains(&name) {
                Some("another Git repository".into())
            } else if info.is_dir() != *is_folder {
                Some(if info.is_dir() { "a folder where a file goes" } else { "a link or a file where a folder goes" }.into())
            } else if name == README {
                stays.insert(README, found.clone());
                continue;
            } else if found != ours {
                Some(format!("the same as {ours} on a disk that ignores case"))
            } else if info.is_dir() {
                look::entry(&theirs.join(".git"))?.map(|_| "another Git repository".into())
            } else if name == IGNORE {
                refuses_lines(dest, &files[IGNORE].bytes)?
            } else {
                taken.push(name);
                continue;
            };
            match why {
                Some(why) => taken.push(format!("{} ({why})", below(found))),
                None if *is_folder => places.push(name),
                None => drop(stays.insert(IGNORE, found.clone())),
            }
        }
    }
    taken.sort();
    Ok((taken, stays))
}

/// What this run made below `top`, which is the destination.
struct Made {
    top: OwnedFd,
    /// Each name, and whether it is a folder.
    all: Vec<(String, bool)>,
}

fn failed(name: &str) -> impl Fn(Errno) -> Trouble {
    move |error| os_error(&error.into(), &path(name))
}

impl Made {
    /// The folder of a name, opened one part at a time, and its last part.
    fn folder<'a>(&mut self, name: &'a str, create: bool) -> Found<(OwnedFd, &'a str)> {
        let mut here = self.top.try_clone()?;
        let mut start = 0;
        while let Some(end) = name[start..].find('/').map(|place| start + place) {
            let (part, whole) = (&name[start..end], &name[..end]);
            if create {
                match mkdirat(&here, path(part), Mode::from_raw_mode(0o777)) {
                    Ok(()) => self.all.push((whole.into(), true)),
                    Err(Errno::EXIST) => {}
                    Err(error) => return Err(failed(whole)(error)),
                }
            }
            here = openat(&here, path(part), FOLDER, Mode::empty()).map_err(failed(whole))?;
            start = end + 1;
        }
        Ok((here, &name[start..]))
    }

    /// One that is there by now is an error.
    fn create(&mut self, name: &str, piece: &Piece) -> Found<()> {
        let (folder, last) = self.folder(name, true)?;
        let flags = OPEN | OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL;
        let file = openat(&folder, path(last), flags, Mode::from_raw_mode(0o600)).map_err(failed(name))?;
        self.all.push((name.into(), false));
        let mut file = File::from(file);
        file.write_all(&piece.bytes).map_err(|error| os_error(&error, &path(name)))?;
        fchmod(&file, Mode::from_raw_mode(piece.mode as _)).map_err(failed(name))
    }

    /// All the lines, or none. What the file had is never written again.
    fn add_lines(&self, ours: &[u8], dest: &Path) -> Found<usize> {
        let (lines, count) = lacks(&bytes(dest, IGNORE)?.unwrap_or_default(), ours);
        if count == 0 {
            return Ok(0);
        }
        let file = openat(&self.top, IGNORE, OPEN | OFlags::WRONLY | OFlags::APPEND, Mode::empty()).map_err(failed(IGNORE))?;
        let size = fstat(&file).map_err(failed(IGNORE))?.st_size;
        let mut file = File::from(file);
        if let Err(error) = file.write_all(&lines) {
            return match ftruncate(&file, size as u64) {
                Ok(()) => Err(os_error(&error, &path(IGNORE))),
                Err(_) => {
                    refuse!("{IGNORE} has some of the lines of SMFF at its end, which could not be taken away: {}", words(&error))
                }
            };
        }
        Ok(count)
    }

    /// Take away what was made, the last first. Gives what is left: a folder where somebody else wrote stays.
    fn undo(&mut self) -> Vec<String> {
        let mut left = Vec::new();
        for (name, is_folder) in std::mem::take(&mut self.all).into_iter().rev() {
            let flags = if is_folder { AtFlags::REMOVEDIR } else { AtFlags::empty() };
            let gone =
                self.folder(&name, false).and_then(|(folder, last)| unlinkat(&folder, path(last), flags).map_err(failed(&name)));
            if gone.is_err_and(|error| !matches!(error, Trouble::Missing(_))) {
                left.push(name);
            }
        }
        left
    }
}

pub struct Installed {
    pub place: String,
    /// The name of the README that was there and stays.
    pub readme: Option<String>,
    /// How many lines its .gitignore received.
    pub lines: usize,
}

fn room(top: &OwnedFd, files: &BTreeMap<String, Piece>) -> Found<()> {
    // A disk that says nothing of its size is tried.
    let Ok(disk) = fstatvfs(top) else { return Ok(()) };
    let needs: u64 = files.values().map(|piece| piece.bytes.len() as u64 + 8192).sum();
    if disk.f_blocks > 0 && disk.f_bavail.saturating_mul(disk.f_frsize) < needs {
        return wrong("there is no room on the disk");
    }
    Ok(())
}

/// What to do with what an export that was killed left there: it has files of ours, and no inventory, which is the last one.
fn of_a_cut_export(release: &Release, dest: &Path, taken: &[String]) -> String {
    let is_ours = |name: &&String| {
        let ours = release.files.get(*name).map(|piece| &piece.bytes);
        ours.is_some() && bytes(dest, name).ok().flatten().as_ref() == ours
    };
    let same = taken.iter().filter(is_ours).count();
    if same == 0 || has(taken, INVENTORY) {
        return String::new();
    }
    format!(
        "\n{same} of these are the same as those of SMFF, as an export that was killed leaves them. If it was so: look at the others, \
         delete the ones of SMFF, and export again"
    )
}

fn fill(release: &Release, dest: &Path, made: &mut Made) -> Found<(Option<String>, usize)> {
    let (mut taken, stays) = compare(&release.files, dest)?;
    // Its own inventory is made here, so it is not among the files that were compared.
    if look::entry(&dest.join(INVENTORY))?.is_some() {
        taken.push(INVENTORY.into());
    }
    if !taken.is_empty() {
        return Err(Trouble::Refused(format!(
            "in the way there:\n  {}{}",
            taken.join("\n  "),
            of_a_cut_export(release, dest, &taken)
        )));
    }
    room(&made.top, &release.files)?;
    let signals = Signals::listen()?;
    let kept: Vec<&str> = stays.keys().copied().collect();
    for (name, piece) in release.files.iter().filter(|(name, _)| !kept.contains(&name.as_str())) {
        signals.proceed()?;
        made.create(name, piece)?;
    }
    // Last, so that an export that was killed never looks like an install.
    made.create(INVENTORY, &release.inventory_without(&kept)?)?;
    signals.proceed()?;
    let lines = if stays.contains_key(IGNORE) { made.add_lines(&release.files[IGNORE].bytes, dest)? } else { 0 };
    Ok((stays.get(README).cloned(), lines))
}

/// Write a release in its place: all of it, or nothing.
pub fn install(release: &Release, smff: &Path, asked: &str) -> Found<Installed> {
    let place = destination(smff, asked)?;
    let dest = path(&place);
    let created = match mkdir(&dest, Mode::from_raw_mode(0o777)) {
        Ok(()) => true,
        Err(Errno::EXIST) => false,
        Err(error) => return Err(failed(&place)(error)),
    };
    let done = open(&dest, FOLDER, Mode::empty()).map_err(failed(&place)).and_then(|top| {
        // Not every disk has locks, and nothing is replaced without one either.
        let _ = retry_on_intr(|| flock(&top, FlockOperation::LockExclusive));
        let mut made = Made { top, all: Vec::new() };
        fill(release, &dest, &mut made).map_err(|error| {
            let left = made.undo();
            let result = if left.is_empty() {
                "nothing was written".into()
            } else {
                format!("this could not be removed: {}", left.join(", "))
            };
            Trouble::Refused(format!("the export to {place} stopped, {result}: {error}"))
        })
    });
    if done.is_err() && created {
        let _ = rmdir(&dest);
    }
    done.map(|(readme, lines)| Installed { place, readme, lines })
}
