//! The framework versions and the baseline of the files it installed, as in inventory.py.
use std::ffi::CStr;
use std::fs::{File, Metadata};
use std::io::{self, Read};
use std::os::fd::OwnedFd;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::MANIFEST;
use base::json::Value;
use base::text::{from_os, from_system, path, quoted};
use rustix::fs::{AtFlags, Dir, FileType, Mode, OFlags, open, openat, statat};
use rustix::io::Errno;

use crate::optional::there;
use crate::python::{Broken, loads, os_error, repr, str_of, utf8};
use crate::safe_fs::resolved;

pub const VERSIONS: &str = ".agents/schemas/versions.json";
pub const INVENTORY: &str = ".harness/installed.json";
pub const LEGACY: &str = "legacy";

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Status {
    pub unchanged: Vec<String>,
    pub modified: Vec<String>,
    pub missing: Vec<String>,
    pub uncertain: Vec<String>,
}

// All four reads follow parent links. Only the inventory itself and an owned file have a rule about the last part.
#[derive(Clone, Copy, PartialEq)]
enum ReadAs {
    Required,
    Document,
    Inventory,
    Owned,
}

impl ReadAs {
    fn metadata(self, file: &Path) -> io::Result<Metadata> {
        match self {
            Self::Owned | Self::Inventory => file.symlink_metadata(),
            Self::Required | Self::Document => file.metadata(),
        }
    }
}

fn same_file(a: &Metadata, b: &Metadata) -> bool {
    a.dev() == b.dev() && a.ino() == b.ino() && a.len() == b.len() && a.mtime() == b.mtime() && a.mtime_nsec() == b.mtime_nsec()
}

/// Only what does not exist is not there. What may not be looked at is refused, or a gate would take it for "not installed".
pub(crate) fn seen(look: io::Result<Metadata>, file: &Path) -> Found<Option<Metadata>> {
    there(look, file).map_err(refused)
}

// pending.left catches ValueError, but not I/O errors.
fn refused(error: Trouble) -> Trouble {
    match error {
        Trouble::Other(why) => Trouble::Refused(why),
        error => error,
    }
}

fn read_with(file: &Path, how: ReadAs, read: impl FnOnce(&mut File) -> io::Result<Vec<u8>>) -> Found<Option<Vec<u8>>> {
    let before = match how.metadata(file) {
        Ok(meta) => meta,
        Err(why) if how == ReadAs::Required => return Err(os_error(&why, file)),
        look => match seen(look, file)? {
            Some(meta) => meta,
            None => return Ok(None),
        },
    };
    if how == ReadAs::Inventory && before.is_symlink() {
        return wrong(format!("{INVENTORY} must not be a symlink"));
    }
    if !before.is_file() {
        if how != ReadAs::Required {
            return Ok(None);
        }
        if before.is_dir() {
            return Err(os_error(&Errno::ISDIR.into(), file));
        }
        return wrong(format!("{} must be a regular file", from_os(file.as_os_str())));
    }
    // Opening the path directly needs only search permission on the directories above the file.
    let mut flags = OFlags::RDONLY | OFlags::CLOEXEC | OFlags::NONBLOCK;
    if matches!(how, ReadAs::Inventory | ReadAs::Owned) {
        flags |= OFlags::NOFOLLOW;
    }
    let failure = |why: io::Error| refused(os_error(&why, file));
    let changed = || Trouble::Late(format!("{} changed while it was being read", from_os(file.as_os_str())));
    let mut handle = File::from(open(file, flags, Mode::empty()).map_err(|why| failure(why.into()))?);
    if !same_file(&before, &handle.metadata().map_err(failure)?) {
        return Err(changed());
    }
    let bytes = read(&mut handle).map_err(failure)?;
    if bytes.len() as u64 != before.len() || !how.metadata(file).is_ok_and(|after| same_file(&before, &after)) {
        return Err(changed());
    }
    Ok(Some(bytes))
}

fn read(file: &Path, how: ReadAs) -> Found<Option<Vec<u8>>> {
    read_with(file, how, |handle| {
        let mut bytes = Vec::new();
        handle.take(handle.metadata()?.len()).read_to_end(&mut bytes)?;
        Ok(bytes)
    })
}

pub(crate) fn document(root: &Path, name: &str) -> Found<Option<Vec<u8>>> {
    let relative = path(name);
    if from_os(relative.as_os_str()) != name {
        return Ok(None);
    }
    // Pathlib drops repeated separators, trailing slashes and "." but preserves ".." after a link.
    let file: PathBuf = root.join(relative).components().collect();
    read(&file, ReadAs::Document)
}

// The payload walk never descends into a symlink below the resolved root.
fn folder(root: &Path, relative: &str) -> rustix::io::Result<OwnedFd> {
    let flags = OFlags::RDONLY | OFlags::CLOEXEC | OFlags::DIRECTORY | OFlags::NOFOLLOW;
    let mut fd = open(root, flags, Mode::empty())?;
    for part in relative.split('/').filter(|part| !part.is_empty()) {
        fd = openat(&fd, path(part), flags, Mode::empty())?;
    }
    Ok(fd)
}

fn payload_entry(parent: &OwnedFd, name: &CStr) -> Option<(String, FileType)> {
    if matches!(name.to_bytes(), b"." | b"..") {
        return None;
    }
    let info = statat(parent, name, AtFlags::SYMLINK_NOFOLLOW).ok()?;
    Some((from_system(name.to_bytes()), FileType::from_raw_mode(info.st_mode)))
}

/// Like os.walk, skip unreadable folders and files that disappear between listing and inspection.
pub fn payload(root: &Path) -> Found<Vec<String>> {
    let root = resolved(root)?;
    let mut found = Vec::new();
    let mut folders = vec![String::new()];
    while let Some(here) = folders.pop() {
        let Ok(parent) = folder(&root, &here) else { continue };
        let Ok(items) = Dir::read_from(&parent) else { continue };
        for (name, kind) in items.flatten().filter_map(|item| payload_entry(&parent, item.file_name())) {
            let place = if here.is_empty() { name.clone() } else { format!("{here}/{name}") };
            match kind {
                FileType::RegularFile if !name.ends_with(".pyc") => found.push(place),
                FileType::Directory if !matches!(name.as_str(), ".git" | ".harness" | "__pycache__" | "node_modules") => {
                    folders.push(place);
                }
                _ => (),
            }
        }
    }
    found.sort();
    Ok(found)
}

pub fn digest(file: &Path) -> Found<String> {
    Ok(sha256(&read(file, ReadAs::Required)?.unwrap()))
}

pub(crate) fn lines(text: &str) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n")
}

pub(crate) fn missing_get(data: &Value) -> String {
    let kind = match data {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::Int(_) | Value::Big(_) => "int",
        Value::Float(_) => "float",
        Value::Text(_) => "str",
        Value::List(_) => "list",
        Value::Dict(_) => "dict",
    };
    format!("'{kind}' object has no attribute 'get'")
}

fn json(root: &Path, name: &str) -> Found<Option<Value>> {
    let required = name == VERSIONS;
    let how = match name {
        VERSIONS => ReadAs::Required,
        INVENTORY => ReadAs::Inventory,
        _ => ReadAs::Document,
    };
    let Some(bytes) = read(&root.join(name), how)? else {
        return Ok(None);
    };
    let invalid = |why: String| Trouble::Other(if required { why } else { format!("{name} is not valid JSON: {why}") });
    let text = utf8(bytes).map_err(|why| invalid(why.to_string()))?;
    match loads(&lines(&text)) {
        Err(Broken::Deep) => Err(Trouble::Refused(format!("{name} is nested too deep"))),
        Err(Broken::Said(why)) => Err(invalid(why)),
        Ok(data) if data.dict().is_some() => Ok(Some(data)),
        Ok(data) if required => Err(Trouble::Refused(missing_get(&data))),
        Ok(_) => wrong(format!("{name} must be an object")),
    }
}

/// Decimal components compare by significant length, then digits. A component can exceed u64.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct VersionPart(usize, String);

impl From<VersionPart> for Value {
    fn from(VersionPart(_, digits): VersionPart) -> Self {
        digits.parse().map_or_else(|_| Self::Big(digits), Self::Int)
    }
}

fn digit(c: char) -> Option<u32> {
    // Decimal alphabets added between base's Unicode 15.1 and Python 3.15's Unicode 17.
    const ZEROS: [u32; 9] = [0x10d40, 0x116d0, 0x116da, 0x11bf0, 0x11de0, 0x16130, 0x16d70, 0x1ccf0, 0x1e5f1];
    base::chars::digit(c).or_else(|| ZEROS.iter().map(|zero| (c as u32).wrapping_sub(*zero)).find(|&v| v < 10))
}

fn digits(text: &str) -> Option<[&str; 3]> {
    let mut parts = text.strip_suffix('\n').unwrap_or(text).split('.');
    let result = [parts.next()?, parts.next()?, parts.next()?];
    (parts.next().is_none() && result.iter().all(|s| !s.is_empty() && s.chars().all(|c| digit(c).is_some()))).then_some(result)
}

pub fn version_key(text: &Value) -> Found<[VersionPart; 3]> {
    let Some(parts) = text.text().and_then(digits) else {
        return wrong(format!("not a framework version: {}", repr(text)));
    };
    for part in parts {
        let n = part.chars().count();
        if n > 4300 {
            return wrong(format!(
                "Exceeds the limit (4300 digits) for integer string conversion: value has {n} digits; \
                 use sys.set_int_max_str_digits() to increase the limit"
            ));
        }
    }
    Ok(parts.map(|part| {
        let number: String = part.chars().map(|one| (b'0' + digit(one).unwrap() as u8) as char).collect();
        let short = number.trim_start_matches('0');
        let short = if short.is_empty() { "0" } else { short };
        VersionPart(short.len(), short.into())
    }))
}

pub fn declared(framework: &Path) -> Found<Value> {
    let data = json(framework, VERSIONS)?.unwrap();
    if data.get("framework_version").and_then(Value::text).and_then(digits).is_none() {
        return wrong("versions.json framework_version must be MAJOR.MINOR.PATCH");
    }
    Ok(data)
}

fn field<'a>(data: &'a Value, key: &str) -> Found<&'a Value> {
    data.get(key).ok_or_else(|| Trouble::Refused(quoted(key)))
}

fn supported(format: &Value) -> Found<&[Value]> {
    field(format, "supported")?.list().ok_or_else(|| Trouble::Refused("supported must be a list".into()))
}

fn joined(items: &[Value]) -> String {
    items.iter().map(str_of).collect::<Vec<_>>().join(", ")
}

fn check(data: &Value, kind: &str, value: &Value) -> Found<()> {
    let choices = supported(field(field(data, "formats")?, kind)?)?;
    let same = |other: &Value| match (value, other) {
        (Value::Int(i), Value::Float(x)) | (Value::Float(x), Value::Int(i)) => x.fract() == 0.0 && *x as i128 == *i as i128,
        _ => value == other,
    };
    if matches!(value, Value::Bool(_)) || !choices.iter().any(same) {
        return wrong(format!(
            "unsupported {kind} format_version {}; this framework ({}) supports {}. Update the framework, \
             or migrate the file, before changing anything.",
            repr(value),
            str_of(field(data, "framework_version")?),
            joined(choices)
        ));
    }
    Ok(())
}

pub fn require_format(framework: &Path, kind: &str, value: &Value) -> Found<Value> {
    check(&declared(framework)?, kind, value)?;
    Ok(value.clone())
}

pub fn check_manifest(root: &Path, framework: &Path) -> Found<Option<Value>> {
    let Some(data) = json(root, MANIFEST)? else { return Ok(None) };
    require_format(framework, "manifest", data.get("version").unwrap_or(&Value::Int(1))).map(Some)
}

/// PurePosixPath must round-trip without dropping any component.
pub fn plain_path(relative: &Value) -> Found<String> {
    if let Some(name) = relative.text()
        && !name.contains('\\')
        && name.split('/').all(|part| !matches!(part, "" | "." | ".."))
    {
        return Ok(name.into());
    }
    wrong(format!("inventory path must be a plain relative path: {}", repr(relative)))
}

fn baseline(value: &Value) -> bool {
    if *value == Value::Null {
        return true;
    }
    let text = str_of(value);
    let name = text.strip_suffix('\n').unwrap_or(&text);
    name.len() == 64 && name.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

pub fn load(root: &Path, framework: &Path) -> Found<Option<Value>> {
    let Some(data) = json(root, INVENTORY)? else { return Ok(None) };
    let versions = declared(framework)?;
    for (kind, key) in [("inventory", "format_version"), ("manifest", "manifest_format"), ("work_record", "work_record_format")] {
        check(&versions, kind, data.get(key).unwrap_or(&Value::Null))?;
    }
    let installed = data.get("framework_version").unwrap_or(&Value::Null);
    let current = field(&versions, "framework_version")?;
    if installed.text() != Some(LEGACY) && version_key(installed)? > version_key(current)? {
        return wrong(format!(
            "{INVENTORY} was written by framework {}, newer than this framework ({}); update the framework before changing anything",
            str_of(installed),
            str_of(current)
        ));
    }
    let Some(files) = data.get("files").and_then(Value::dict) else {
        return wrong(format!("{INVENTORY} files must be an object"));
    };
    for (relative, entry) in files {
        plain_path(&Value::Text(relative.clone()))?;
        if !matches!(entry.get("ownership").and_then(Value::text), Some("framework" | "seed"))
            || !baseline(entry.get("sha256").unwrap_or(&Value::Null))
        {
            return wrong(format!("{INVENTORY} entry for {relative} is malformed"));
        }
    }
    Ok(Some(data))
}

pub fn status(root: &Path, framework: &Path) -> Found<Option<(Value, Status)>> {
    let root = resolved(root)?;
    let Some(data) = load(&root, framework)? else { return Ok(None) };
    let mut result = Status::default();
    let mut files: Vec<_> = field(&data, "files")?.dict().unwrap().iter().collect();
    files.sort_by_key(|(name, _)| name);
    for (relative, entry) in files {
        let name = path(relative);
        let file = root.join(&name);
        let plain =
            from_os(name.as_os_str()) == *relative && seen(file.symlink_metadata(), &file)?.is_some_and(|meta| meta.is_file());
        let group = if !plain {
            &mut result.missing
        } else {
            match field(entry, "sha256")? {
                Value::Null if field(entry, "ownership")?.text() == Some("seed") => &mut result.modified,
                Value::Null => &mut result.uncertain,
                baseline => match read(&file, ReadAs::Owned)? {
                    None => &mut result.missing,
                    Some(bytes) if baseline.text() == Some(&sha256(&bytes)) => &mut result.unchanged,
                    Some(_) => &mut result.modified,
                },
            }
        };
        group.push(relative.clone());
    }
    Ok(Some((data, result)))
}

pub fn describe(root: &Path, framework: &Path) -> Found<String> {
    let data = declared(framework)?;
    let mut lines = vec![format!("framework {}", str_of(field(&data, "framework_version")?))];
    for kind in ["manifest", "work_record", "inventory"] {
        let info = field(field(&data, "formats")?, kind)?;
        lines.push(format!("{kind} format {} (supported: {})", str_of(field(info, "current")?), joined(supported(info)?)));
    }
    let minimum = field(field(&data, "update_from")?, "minimum")?;
    lines.push(format!("updates from {} or later; older installs use inventory-adopt", str_of(minimum)));
    lines.push(match status(root, framework)? {
        None => format!("installed: no {INVENTORY} (this is the framework source, or a legacy install)"),
        Some((installed, result)) => format!(
            "installed: {} — {} unchanged, {} modified, {} missing, {} uncertain",
            str_of(field(&installed, "framework_version")?),
            result.unchanged.len(),
            result.modified.len(),
            result.missing.len(),
            result.uncertain.len()
        ),
    });
    Ok(lines.join("\n"))
}

#[cfg(test)]
#[path = "../tests/unit/inventory.rs"]
mod tests;
