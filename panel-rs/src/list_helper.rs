//! Only the checkout that built the panel supplies its helpers. Neither --root nor a
//! catalogue supplied with --home is a source of executable code.
use std::collections::{HashMap, HashSet};
use std::io::{BufRead, BufReader, Read};
use std::process::{Command, ExitCode, Stdio};
use std::sync::{LazyLock, Mutex, mpsc};
use std::thread;
use std::time::{Duration, Instant};

use crate::bridge;
use crate::json::{Value, parse_bytes};
use crate::sync::locked;
use crate::text::path;

const LIB: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../.agents/lib/");
const SECONDS: Duration = Duration::from_secs(2);
const AGAIN: Duration = Duration::from_secs(60);

fn python(script: &str, folders: &[String]) -> Command {
    let mut command = Command::new("python3");
    command.env("PATH", bridge::for_roots(folders, None, &[]).paths());
    command.args(["-E", "-s", "-B"]).arg(format!("{LIB}{script}"));
    command.env_remove("PYTHONPATH").env_remove("PYTHONHOME").env("PYTHONNOUSERSITE", "1").env("PYTHONDONTWRITEBYTECODE", "1");
    command
}

/// Keep the writer, signer, list lock and both order checks in one program.
pub fn change(started: &str, action: &str, folders: &[String]) -> std::io::Result<ExitCode> {
    // panel.py diagnoses a broken list itself, without changing it.
    let mut excluded = crate::list::unresolved().unwrap_or_default();
    excluded.push(started.into());
    excluded.extend_from_slice(folders);
    let mut command = python("panel.py", &excluded);
    command.arg(path(&format!("--root={started}")));
    if let [folder] = folders {
        command.arg(path(&format!("{action}={folder}")));
    } else {
        command.arg(action).args(folders.iter().map(|one| path(one)));
    }
    let status = command.status()?;
    Ok(ExitCode::from(status.code().and_then(|code| u8::try_from(code).ok()).unwrap_or(1)))
}

/// Unlike an ordinary command, each complete line still counts after a timeout.
fn ask(folders: &[String], led: &mut HashMap<String, String>) {
    let until = Instant::now() + SECONDS;
    let (ready, wait) = mpsc::channel();
    let roots = folders.to_owned();
    // Include discovery in the disk deadline, before starting the resolver.
    thread::spawn(move || {
        let _ = ready.send(python("panel_list.py", &roots));
    });
    let Ok(mut command) = wait.recv_timeout(SECONDS) else { return };
    command.args(folders.iter().map(|one| path(one))).stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(&mut command, 0);
    let Ok(mut child) = command.spawn() else { return };
    let (send, receive) = mpsc::channel();
    let out = child.stdout.take().unwrap();
    thread::spawn(move || {
        let mut reader = BufReader::new(out.take(crate::process::LARGEST));
        let mut line = Vec::new();
        while reader.read_until(b'\n', &mut line).is_ok_and(|n| n > 0) {
            if !line.ends_with(b"\n") || send.send(std::mem::take(&mut line)).is_err() {
                break;
            }
        }
    });
    while let Ok(line) = receive.recv_timeout(until.saturating_duration_since(Instant::now())) {
        if let Some(Value::List(row)) = parse_bytes(&line)
            && let [Value::Int(at), Value::Text(real), _] = row.as_slice()
            && let Some(folder) = folders.get(*at as usize)
        {
            led.insert(folder.clone(), real.clone());
        }
    }
    #[cfg(unix)]
    if let Some(group) = i32::try_from(child.id()).ok().and_then(rustix::process::Pid::from_raw) {
        let _ = rustix::process::kill_process_group(group, rustix::process::Signal::KILL);
    }
    let _ = child.kill();
    // Even SIGKILL can be delayed by a dead disk.
    thread::spawn(move || child.wait());
}

#[derive(Default)]
struct Cache {
    last: Vec<String>,
    until: Option<Instant>,
    led: HashMap<String, String>,
}

impl Cache {
    fn resolve(&mut self, folders: Vec<String>, ask: impl FnOnce(&[String], &mut HashMap<String, String>)) -> Vec<String> {
        if folders != self.last || self.until.is_none_or(|until| Instant::now() >= until) {
            ask(&folders, &mut self.led);
            self.last = folders;
            self.until = Some(Instant::now() + AGAIN);
        }
        let mut seen = HashSet::new();
        self.last.iter().map(|one| self.led.get(one).unwrap_or(one)).filter(|one| seen.insert(*one)).cloned().collect()
    }
}

pub fn resolve(folders: Vec<String>) -> Vec<String> {
    static CACHE: LazyLock<Mutex<Cache>> = LazyLock::new(Mutex::default);
    locked(&CACHE).resolve(folders, ask)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_last_list_stays_fresh_but_every_path_keeps_its_last_answer() {
        let mut cache = Cache::default();
        let list = || vec!["alias".into(), "other".into(), "real".into()];
        let first = cache.resolve(list(), |_, led| {
            led.insert("alias".into(), "real".into());
        });
        assert_eq!(first, ["real", "other"]);
        assert_eq!(cache.resolve(list(), |_, _| panic!()), first);
        cache.until = Some(Instant::now());
        assert_eq!(
            cache.resolve(list(), |_, led| {
                led.insert("alias".into(), "moved".into());
            }),
            ["moved", "other", "real"]
        );
        assert_eq!(cache.resolve(vec!["alias".into()], |_, _| {}), ["moved"]);
        assert_eq!(cache.resolve(list(), |_, _| {}), ["moved", "other", "real"]);
    }
}
