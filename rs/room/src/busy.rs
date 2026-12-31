use crate::git::unknown;
use activity::sessions::{Key, Session, key, open, word};
use base::error::Found;
use base::json::{Value, parse_bytes};
use kernel::{git_state, look};
use orders::copies::resolved;
use orders::place::Orders;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::env;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

pub type Starts = HashMap<u32, String>;

// Linux derives lstart from the boot time, which can move between snapshots.
pub(super) fn same(a: &str, b: &str, linux: bool) -> Option<bool> {
    if a == b || !linux {
        return Some(a == b);
    }
    let utc = |s: &str| {
        let fields: Vec<_> = s.split_ascii_whitespace().collect();
        let [_, month, day, time, year] = fields.as_slice() else { return None };
        let n = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(' ').position(|m| m == *month)? + 1;
        orders::record::seconds(&format!("{year}-{n:02}-{day:0>2}T{time}Z"))
    };
    Some(utc(a)?.abs_diff(utc(b)?) <= 2)
}

#[cfg(target_os = "linux")]
fn folders() -> Found<Vec<PathBuf>> {
    use std::fs;
    use std::io::ErrorKind;
    use std::os::unix::fs::MetadataExt;
    let mut paths = vec![];
    for item in fs::read_dir("/proc")? {
        let item = item?;
        if item.file_name().to_string_lossy().parse::<u32>().is_err() {
            continue;
        }
        let meta = match item.metadata() {
            Err(e) if e.kind() == ErrorKind::NotFound => continue,
            meta => meta?,
        };
        if meta.uid() != rustix::process::getuid().as_raw() {
            continue;
        }
        match fs::read_link(item.path().join("cwd")) {
            Ok(path) => paths.push(path),
            // One with more rights than ours hides it, as `systemd --user` always does: no agent, nor what it starts, is so.
            Err(e) if matches!(e.kind(), ErrorKind::NotFound | ErrorKind::PermissionDenied) => (),
            Err(e) => return Err(e.into()),
        }
    }
    if paths.is_empty() {
        return Err(unknown());
    }
    Ok(paths)
}

#[cfg(not(target_os = "linux"))]
fn folders() -> Found<Vec<PathBuf>> {
    use std::os::unix::ffi::OsStrExt;
    use std::process::Command;

    let uid = rustix::process::getuid().as_raw().to_string();
    let out = Command::new("lsof").args(["-nP", "-a", "-u", &uid, "-d", "cwd", "-Fpn0"]).output()?;
    if !out.status.success() {
        return Err(unknown());
    }
    let mut paths = vec![];
    for field in out.stdout.split(|b| *b == 0) {
        if let Some(name) = field.strip_prefix(b"n") {
            let path = PathBuf::from(std::ffi::OsStr::from_bytes(name));
            if !path.is_absolute() {
                return Err(unknown());
            }
            paths.push(path);
        }
    }
    if paths.is_empty() {
        return Err(unknown());
    }
    Ok(paths)
}

fn rows(path: &Path) -> Found<Vec<Value>> {
    let bytes = look::read(path, 3_000_000)?.unwrap_or_default();
    bytes.split(|b| *b == b'\n').filter(|line| !line.is_empty()).map(|line| parse_bytes(line).ok_or_else(unknown)).collect()
}

pub fn sessions(dir: &Path, now: Option<&Starts>) -> Found<BTreeMap<Key, Session>> {
    let events = rows(&dir.join("activity.jsonl"))?;
    let mut legacy = HashMap::new();
    for row in &events {
        if word(row, "event")? == "session started" {
            let (id, cli) = key(row)?;
            let at = word(row, "at")?.to_owned();
            legacy.entry((id, at)).and_modify(|v| *v = None).or_insert(Some(cli));
        }
    }
    let mut live = open(events)?;
    if let Some(now) = now {
        let mut last = HashMap::new();
        for row in rows(&dir.join("processes.jsonl"))? {
            let (id, mut cli) = key(&row)?;
            if cli.is_empty() {
                let Some(Some(owner)) = legacy.get(&(id.clone(), word(&row, "at")?.into())) else { continue };
                cli.clone_from(owner);
            }
            last.insert((id, cli), row);
        }
        for (id, row) in last {
            let Some(open) = live.get_mut(&id) else { continue };
            let Some(Value::Int(pid)) = row.get("pid") else { continue };
            let Ok(pid) = u32::try_from(*pid) else { continue };
            let started = word(&row, "started")?;
            if !open.repeated && pid > 1 && pid <= i32::MAX as u32 && started.len() == 24 && word(&row, "at")? == open.at {
                match now.get(&pid).map_or(Some(false), |date| same(date, started, cfg!(target_os = "linux"))) {
                    Some(true) => open.pid = Some(pid),
                    Some(false) => {
                        live.remove(&id);
                    }
                    None => (),
                }
            }
        }
    }
    Ok(live)
}

#[derive(Clone)]
pub struct Context {
    pub since: SystemTime,
    pub verify: PathBuf,
    pub cwd: Option<Vec<PathBuf>>,
    pub starts: Option<Starts>,
}

impl Context {
    pub fn with_starts(main: &Path, common: &Path, starts: Option<Starts>) -> Found<Self> {
        let verify = env::var_os("HARNESS_VERIFY_DIR")
            .map_or_else(|| git_state::verification_place(main, Some(common)), |v| Ok(v.into()))?;
        Ok(Self { since: SystemTime::now() - Duration::from_secs(3600), verify: resolved(&verify), cwd: folders().ok(), starts })
    }
}

#[derive(Default)]
pub struct Busy {
    fault: Option<&'static str>,
    live: HashMap<String, Vec<String>>,
    orders: HashSet<PathBuf>,
    queue: HashSet<PathBuf>,
}

impl Busy {
    pub fn read(common: &Path, main: &Path, ctx: &Context) -> Found<Self> {
        let mut busy = Self::default();
        let dir = common.join("smff");
        let Ok(live) = sessions(&dir, ctx.starts.as_ref()) else {
            busy.fault = Some(if sessions(&dir, None).is_err() { "activity.jsonl" } else { "processes.jsonl" });
            return Ok(busy);
        };
        for ((id, cli), session) in live {
            let id = if cli.is_empty() { id } else { format!("{cli}/{id}") };
            for name in session.names {
                busy.live.entry(name).or_default().push(id.clone());
            }
        }
        if let Some(orders) = Orders::of(common)? {
            for (_, record) in orders.list()? {
                let record = record?;
                if record.running() {
                    busy.orders.insert(resolved(&main.join(word(record.value(), "folder")?)));
                }
            }
        }
        if let Some(data) = look::read(&ctx.verify.join("queue.json"), 16 << 20)? {
            let value = parse_bytes(&data).ok_or_else(unknown)?;
            for item in value.list().ok_or_else(unknown)? {
                busy.queue.insert(resolved(Path::new(word(item, "root")?)));
            }
        }
        Ok(busy)
    }

    pub fn who(&self, root: &Path) -> &[String] {
        root.file_name().and_then(|n| n.to_str()).and_then(|name| self.live.get(name)).map_or(&[], Vec::as_slice)
    }
    pub fn why(&self, ctx: &Context, common: &Path, root: &Path, ours: bool) -> Found<Option<&'static str>> {
        Ok(if self.fault.is_some() {
            self.fault
        } else if git_state::in_verification_tree(root)? || root.starts_with(&ctx.verify) {
            Some("verification")
        } else if self.queue.contains(root) {
            Some("queued")
        } else if !self.who(root).is_empty() {
            Some("session")
        } else if self.orders.contains(root)
            || (!ours && Orders::of(common)?.is_some_and(|o| !matches!(o.holder(root), Ok(None))))
        {
            Some("order")
        } else if kernel::judge::whole(root).is_err() {
            Some("update")
        } else if ctx.cwd.as_ref().ok_or_else(unknown)?.iter().any(|cwd| cwd.starts_with(root)) {
            Some("process")
        } else {
            None
        })
    }
}
