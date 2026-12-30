//! A property's type on the wire and in the local log can differ. In particular a commit of digits is still a word.
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::path;
use kernel::events::{self, Kind};
use kernel::look;

use crate::{LISTENERS, telemetry};

pub(super) fn valid(name: &str) -> bool {
    (2..=41).contains(&name.len())
        && name.as_bytes()[0].is_ascii_lowercase()
        && name.bytes().all(|c| c == b' ' || c.is_ascii_lowercase())
}

fn typed(s: &str) -> Value {
    match s {
        "true" => Value::Bool(true),
        "false" => Value::Bool(false),
        _ => s
            .trim()
            .parse()
            .map(Value::Int)
            .or_else(|_| s.trim().parse().map(Value::Float))
            .unwrap_or_else(|_| Value::Text(s.into())),
    }
}

#[derive(Default)]
struct Event {
    local: BTreeMap<String, Value>,
    properties: BTreeMap<String, Value>,
}

impl Event {
    fn pair(&mut self, event: &str, pair: &str, local_only: bool) {
        let Some((key, raw)) = pair.split_once('=') else { return };
        let number = events::KNOWN.iter().find(|(name, _)| *name == event).is_some_and(|(_, fields)| {
            fields.iter().any(|(field, kind)| *field == key && matches!(kind, Kind::Count | Kind::Seconds))
        });
        self.local.insert(key.into(), if number { typed(raw) } else { Value::Text(raw.into()) });
        if !local_only {
            self.properties.insert(key.into(), typed(raw));
        }
    }

    fn checks(&mut self, exit: Option<i64>, seconds: Option<i64>, log: Option<&Path>) {
        if let Some((passed, failed)) = log.and_then(counts) {
            for (key, n) in [("passed", passed), ("failed", failed)] {
                self.properties.insert(key.into(), Value::Int(n));
                self.local.insert(key.into(), Value::Int(n));
            }
        }
        if let Some(exit) = exit {
            let result = Value::Text(if exit == 0 { "pass" } else { "fail" }.into());
            self.local.insert("result".into(), result.clone());
            self.properties.insert("result".into(), result);
            self.properties.insert("exit_code".into(), Value::Int(exit));
            let fresh = self.properties.get("fresh") == Some(&Value::Bool(true));
            self.properties.insert("fresh".into(), Value::Bool(fresh));
            if let Some(Value::Text(mode)) = self.properties.get_mut("mode") {
                match mode.as_str() {
                    "all" => *mode = "full".into(),
                    "spec" | "go" | "py" | "ts" => mode.push_str("_only"),
                    _ => {}
                }
            }
        }
        if let Some(seconds) = seconds {
            self.properties.insert("duration_s".into(), Value::Int(seconds));
            self.local.insert("seconds".into(), Value::Int(seconds));
        }
    }

    fn tell(self, root: &Path, event: &str, log_only: bool) {
        let local = self.local.into_iter().collect::<Vec<_>>();
        let properties = self.properties.into_iter().collect::<Vec<_>>();
        events::emit(root, event, (!log_only).then_some(properties.as_slice()), Some(&local), LISTENERS);
    }
}

// Read only a complete log. An error, an empty file or a log that is still growing gives no counts.
fn counts(file: &Path) -> Option<(i64, i64)> {
    let bytes = look::read(file, base::process::LARGEST).ok()??;
    if bytes.is_empty() {
        return None;
    }
    let (mut passed, mut failed) = (0, 0);
    for line in bytes.split(|&b| b == b'\n') {
        let has = |marker: &[u8]| line.windows(marker.len()).any(|part| part == marker);
        passed += i64::from(has(b"[PASS]"));
        failed += i64::from(has(b"[FAIL]") || has(b"[ERROR]"));
    }
    Some((passed, failed))
}

/// A real run (no --group). The caller retains its own exit code.
pub fn checks_finished(root: &Path, exit: u8, seconds: i64, mode: &str, fresh: bool, log: Option<&Path>) {
    let mut event = Event::default();
    event.properties.insert("mode".into(), Value::Text(mode.into()));
    event.properties.insert("fresh".into(), Value::Bool(fresh));
    event.checks(Some(exit.into()), Some(seconds), log);
    event.tell(root, "checks finished", false);
}

pub(super) fn run(args: &[String]) -> Found<u8> {
    if let [option, root] = args
        && option == "--root"
        && telemetry::is_worker()
    {
        telemetry::worker(&path(root));
        return Ok(0);
    }
    let mut root = PathBuf::from(".");
    let (mut name, mut feature, mut count_log) = (None, None, None);
    let (mut exit, mut seconds, mut log_only) = (None, None, false);
    let (mut props, mut log) = (Vec::new(), Vec::new());
    let mut args = args.iter().map(String::as_str);
    while let Some(arg) = args.next() {
        if arg == "--log-only" {
            log_only = true;
        } else if arg.starts_with("--") {
            let (key, inline) = arg.split_once('=').map_or((arg, None), |(k, v)| (k, Some(v)));
            let value = inline
                .or_else(|| args.next().filter(|s| !s.starts_with("--")))
                .ok_or_else(|| Trouble::Other("emit: expected an option value".into()))?;
            let number = || value.parse::<i64>().map_err(|_| Trouble::Other("emit: expected a whole number".into()));
            match key {
                "--root" => root = path(value),
                "--feature-id" => feature = Some(value),
                "--prop" => props.push(value),
                "--log" => log.push(value),
                "--check-exit" => exit = Some(number()?),
                "--check-secs" => seconds = Some(number()?),
                "--count-log" => count_log = Some(path(value)),
                _ => return wrong("emit: unknown option"),
            }
        } else if name.replace(arg).is_some() {
            return wrong("emit: expected one event name");
        }
    }
    let Some(name) = name.filter(|s| valid(s)) else {
        return wrong("emit: event name must match [a-z][a-z ]{1,40}");
    };
    let mut event = Event::default();
    if let Some(id) = feature.filter(|s| !s.is_empty()) {
        event.properties.insert("feature_id".into(), Value::Text(id.into()));
        event.local.insert("feature".into(), Value::Text(id.into()));
    }
    for pair in props {
        event.pair(name, pair, false);
    }
    for pair in log {
        event.pair(name, pair, true);
    }
    event.checks(exit, seconds, count_log.as_deref());
    event.tell(&root, name, log_only);
    Ok(0)
}
