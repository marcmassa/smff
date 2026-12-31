use super::*;
use base::json::{Object, parse};
use busy::{Starts, sessions};
use desk::{sync::locked, values::text};
use rustix::process::{Pid, Signal, kill_process_group};
use std::collections::{BTreeMap, HashMap};
use std::io::{BufRead, BufReader, Read};
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

#[derive(Default)]
struct Usage {
    cpu: f64,
    bytes: u64,
    children: Vec<u32>,
}

#[derive(Default)]
struct Table {
    starts: Starts,
    usage: HashMap<u32, Usage>,
}

impl Table {
    fn read(text: &str) -> Option<Self> {
        let mut table = Self::default();
        for row in text.lines() {
            let row = row.trim_end();
            let (fields, start) = row.split_at_checked(row.len().checked_sub(24)?)?;
            let mut fields = fields.split_ascii_whitespace();
            let pid = fields.next()?.parse().ok()?;
            let parent = fields.next()?.parse().ok()?;
            let cpu: f64 = fields.next()?.parse().ok()?;
            let bytes = fields.next()?.parse::<u64>().ok()?.checked_mul(1024)?;
            if fields.next().is_some() || !cpu.is_finite() || cpu < 0. || table.starts.insert(pid, start.into()).is_some() {
                return None;
            }
            let process = table.usage.entry(pid).or_default();
            process.cpu = cpu;
            process.bytes = bytes;
            table.usage.entry(parent).or_default().children.push(pid);
        }
        Some(table)
    }

    fn sample() -> Option<Self> {
        let out = Command::new("ps")
            .env("LC_ALL", "C")
            .env("TZ", "UTC")
            .args(["-ax", "-o", "pid=,ppid=,%cpu=,rss=,lstart="])
            .output()
            .ok()?;
        let table = Self::read(std::str::from_utf8(&out.stdout).ok()?)?;
        (out.status.success() && table.starts.contains_key(&std::process::id())).then_some(table)
    }

    fn totals(&self, dir: &Path) -> Found<Vec<Value>> {
        let mut groups = HashMap::<_, Vec<_>>::new();
        for (id, session) in sessions(dir, Some(&self.starts))? {
            if let Some(pid) = session.pid {
                groups.entry(pid).or_default().push(id);
            }
        }
        let mut result = vec![];
        for (pid, ids) in groups {
            let (mut cpu, mut bytes) = (0., 0_u64);
            let mut seen = HashSet::new();
            let mut todo = vec![pid];
            while let Some(n) = todo.pop() {
                if !seen.insert(n) {
                    return Err(unknown());
                }
                let item = &self.usage[&n];
                cpu += item.cpu;
                bytes = bytes.checked_add(item.bytes).ok_or_else(unknown)?;
                todo.extend(&item.children);
            }
            let shared = ids.len() > 1;
            for id in ids {
                result.push(dict!("session"=>id, "cpu"=>Value::Float(cpu), "memory"=>bytes,
                    "processes"=>seen.len(), "shared"=>shared));
            }
        }
        Ok(result)
    }
}

pub(super) fn starts() -> Option<Starts> {
    Table::sample().map(|t| t.starts)
}

fn send(line: Value) -> Found<()> {
    writeln!(io::stdout().lock(), "{}", line.to_json())?;
    Ok(())
}

fn scan(project: &Project, starts: Option<Starts>) -> Found<()> {
    let ctx = Context::with_starts(&project.entries[0].path, &project.common, starts)?;
    inventory(project, &ctx, |entry, copy, total| {
        let paths = &copy.tree.ignored;
        if paths.len() > 50 {
            send(dict!("digest"=>&copy.digest, "paths"=>&paths[..]))?;
        }
        send(dict!("copy"=>copy.json(entry, 50), "total"=>total))
    })?;
    send(dict!("version"=>desk::secret::token(12)?))
}

fn stream(root: &Path) -> Found<()> {
    let project = Project::at(root)?;
    let dir = project.common.join("smff");
    let mut scan_once = Some(project);
    loop {
        let before = Instant::now();
        let table = Table::sample();
        let values = table.as_ref().and_then(|t| t.totals(&dir).ok()).unwrap_or_default();
        let elapsed = before.elapsed();
        send(dict!("sessions"=>values, "age"=>elapsed.as_millis() as u64))?;
        if let Some(project) = scan_once.take() {
            thread::spawn(move || {
                if let Err(e) = scan(&project, table.map(|t| t.starts)) {
                    let _ = send(dict!("error"=>e.said()));
                }
            });
        }
        thread::sleep(Duration::from_secs(3).saturating_sub(before.elapsed()));
    }
}

pub(super) fn observe(root: &Path) -> Found<u8> {
    let mut input = io::stdin().lock();
    input.read_exact(&mut [0])?;
    let root = root.to_path_buf();
    thread::spawn(move || {
        if let Err(e) = stream(&root) {
            let _ = send(dict!("error"=>e.said()));
        }
    });
    // EOF also ends the worker if the panel itself disappears.
    let _ = input.read(&mut [0]);
    Ok(0)
}

#[derive(Default)]
struct View {
    paths: HashMap<String, Value>,
    copies: Vec<Value>,
    total: u64,
    sessions: Vec<Value>,
    sampled: Option<Instant>,
    version: Option<String>,
    error: Option<String>,
}

impl View {
    fn add(&mut self, line: Value) {
        if let (Some(copy), Some(Value::Int(total))) = (line.get("copy"), line.get("total")) {
            self.copies.push(copy.clone());
            self.total = *total as u64;
        } else if let (Some(key), Some(paths)) = (text(&line, "digest"), line.get("paths")) {
            self.paths.insert(key.into(), paths.clone());
        } else if let (Some(Value::List(list)), Some(Value::Int(age))) = (line.get("sessions"), line.get("age")) {
            self.sessions.clone_from(list);
            self.sampled = Instant::now().checked_sub(Duration::from_millis(*age as u64));
        } else {
            self.error = text(&line, "error").map(String::from);
            self.version = text(&line, "version").map(String::from);
        }
    }

    fn json(&self, since: Option<&str>, waiting: bool) -> String {
        let mut out = String::new();
        let age = self.sampled.map(|t| t.elapsed().as_millis() as u64);
        let mut reply = Object::new(&mut out);
        if since.is_none() || self.version.as_deref() != since {
            reply.put("copies", &self.copies);
        }
        let sessions = if age.is_some_and(|a| a < 10000) { self.sessions.as_slice() } else { &[] };
        reply
            .put("total", &self.total)
            .put("sessions", sessions)
            .put("age", &age)
            .put("version", &self.version)
            .put("waiting", &waiting)
            .put("done", &self.version.is_some())
            .put("error", &self.error);
        reply.end();
        out
    }
}

struct Worker(Child);

impl Drop for Worker {
    fn drop(&mut self) {
        let _ = kill_process_group(Pid::from_child(&self.0), Signal::KILL);
        let _ = self.0.wait();
    }
}

struct Watch {
    asked: Instant,
    child: Option<Worker>,
    view: Arc<Mutex<View>>,
}

// None reserves the project for a confirmed cleanup until the action queue drains.
static ACTIVE: Mutex<BTreeMap<String, Option<Watch>>> = Mutex::new(BTreeMap::new());

pub fn pause(root: &str) {
    let old = locked(&ACTIVE).insert(root.into(), None);
    drop(old);
}

pub fn resume() {
    locked(&ACTIVE).retain(|_, entry| entry.is_some());
}

fn read(root: &str, view: &Arc<Mutex<View>>) -> Found<()> {
    let mut cmd = Command::new(env::current_exe()?);
    cmd.current_dir("/")
        .args(["room", "--root", root, "--observe"])
        .process_group(0)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let mut child = Worker(base::process::start(&mut cmd)?);
    let output = child.0.stdout.take().ok_or_else(unknown)?;
    {
        let mut all = locked(&ACTIVE);
        let Some(Some(w)) = all.get_mut(root) else { return Ok(()) };
        if !Arc::ptr_eq(&w.view, view) {
            return Ok(());
        }
        child.0.stdin.as_mut().unwrap().write_all(&[1])?;
        w.child = Some(child);
    }
    for line in BufReader::new(output).lines() {
        let row = parse(&line?).ok_or_else(unknown)?;
        locked(view).add(row);
    }
    Ok(())
}

fn start(root: String, view: Arc<Mutex<View>>) {
    let began = Instant::now();
    let (key, data) = (root.clone(), view.clone());
    thread::spawn(move || {
        let _ = read(&key, &data);
        locked(&data).error = Some("measurement interrupted".into());
    });
    loop {
        thread::sleep(Duration::from_millis(200));
        let mut all = locked(&ACTIVE);
        let Some(Some(w)) = all.get(&root) else { return };
        if !Arc::ptr_eq(&w.view, &view) {
            return;
        }
        if w.asked.elapsed().as_secs() >= 4 || began.elapsed().as_secs() >= 3 && locked(&view).error.is_some() {
            let old = all.remove(&root);
            drop(all);
            drop(old);
            return;
        }
    }
}

pub fn answer(root: &str, page: Option<(&str, usize)>, since: Option<&str>) -> Found<String> {
    let mut all = locked(&ACTIVE);
    let now = Instant::now();
    let scanning = |w: &Watch| {
        let view = locked(&w.view);
        view.version.is_none() && view.error.is_none()
    };
    if !all.contains_key(root) && !all.values().flatten().any(scanning) {
        let view = Arc::default();
        all.insert(root.into(), Some(Watch { asked: now, child: None, view: Arc::clone(&view) }));
        let key = root.to_owned();
        thread::spawn(move || start(key, view));
    }
    let Some(Some(w)) = all.get_mut(root) else { return Ok(View::default().json(None, true)) };
    w.asked = now;
    let data = w.view.clone();
    drop(all);
    let view = locked(&data);
    if let Some((key, from)) = page {
        let list = view.paths.get(key).and_then(Value::list).and_then(|v| v.get(from..)).ok_or_else(unknown)?;
        return Ok(list[..list.len().min(50)].to_json());
    }
    Ok(view.json(since, false))
}

#[cfg(test)]
#[path = "../tests/unit/watch.rs"]
mod tests;
