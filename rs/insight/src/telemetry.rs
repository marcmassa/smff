//! PostHog is opt-in. The detached copy gets only guarded properties on its pipe, never the activity fields.
//! It checks the opt-in again before starting curl. Neither process prints a network error or a request.
use std::collections::BTreeMap;
use std::env;
use std::io::{self, Read, Write};
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{SystemTime, UNIX_EPOCH};

use base::error::Found;
use base::json::{self, Json, Value};
use kernel::events::{Fields, Listener};
use kernel::{git_state, inventory, optional};

use crate::emit;

const WORKER: &str = "SMFF_EMIT_WORKER";
const MAX_INPUT: u64 = base::files::LIST;
pub struct Telemetry;

impl Listener for Telemetry {
    fn place(&self) -> (&'static str, &'static str) {
        ("insight", "telemetry")
    }

    fn receive(&self, root: &Path, event: &str, properties: Option<&Fields>, _: Option<&Fields>) -> Found<()> {
        if let Some(fields) = properties
            && emit::valid(event)
            && settings(root).is_some()
        {
            let input = Value::List(vec![Value::Text(event.into()), Value::Dict(guard(fields))]).to_json();
            if input.len() as u64 <= MAX_INPUT {
                let _ = start(root, input);
            }
        }
        Ok(())
    }
}

fn variable(key: &str) -> Option<String> {
    env::var(key).ok().filter(|s| !s.trim().is_empty())
}

pub(super) fn agent() -> String {
    if let Some(name) = variable("HARNESS_AGENT").filter(|s| safe(s)) {
        name
    } else if variable("CLAUDECODE").is_some() {
        "claude-code".into()
    } else if env::vars_os().any(|(key, _)| key.as_encoded_bytes().starts_with(b"CODEX_")) {
        "codex".into()
    } else if variable("GEMINI_CLI").is_some() {
        "gemini".into()
    } else {
        "unknown".into()
    }
}

struct Settings {
    url: String,
    token_env: String,
    token: String,
    project: Option<String>,
}

fn settings(root: &Path) -> Option<Settings> {
    if variable("HARNESS_TELEMETRY").is_some_and(|s| s.trim().eq_ignore_ascii_case("off")) {
        return None;
    }
    let manifest = optional::manifest(root).ok()?;
    let config = manifest.get("telemetry")?.get("posthog")?;
    config.dict()?;
    let key = config.get("token_env").map_or(Some("POSTHOG_API_KEY"), Value::text)?;
    if key.is_empty() || key == WORKER || key.contains(['=', '\0']) {
        return None;
    }
    let token = variable(key)?;
    let host = match config.get("host") {
        Some(value) => value.text()?.to_owned(),
        None => variable("POSTHOG_HOST").unwrap_or_else(|| "https://us.i.posthog.com".into()),
    };
    let host = host.trim_end_matches('/');
    let address = host.strip_prefix("https://").or_else(|| host.strip_prefix("http://"))?;
    if address.is_empty()
        || address.starts_with('/')
        || address.contains(['@', '?', '#', '\\'])
        || address.chars().any(|c| c.is_control() || c.is_whitespace())
    {
        return None;
    }
    let project = config.get("project_label").and_then(Value::text).filter(|s| !s.is_empty() && safe(s)).map(String::from);
    Some(Settings { url: format!("{host}/i/v0/e/"), token_env: key.into(), token, project })
}

fn safe(s: &str) -> bool {
    s.len() <= 64 && s.bytes().all(|c| c.is_ascii_alphanumeric() || b"_.:+ -".contains(&c))
}

fn allowed(value: &Value) -> bool {
    match value {
        Value::Text(s) => safe(s),
        Value::Bool(_) | Value::Int(_) => true,
        Value::Float(n) => n.is_finite(),
        Value::List(items) => items.len() <= 20 && items.iter().all(|item| item.text().is_some_and(safe)),
        _ => false,
    }
}

fn guard(fields: &Fields) -> Vec<(String, Value)> {
    fields
        .iter()
        .filter(|(key, value)| {
            (1..=41).contains(&key.len())
                && key.as_bytes()[0].is_ascii_lowercase()
                && key.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_')
                && !matches!(key.as_str(), "harness_agent" | "harness_version" | "harness_project")
                // Short session text and report bodies can pass the character check too.
                && !matches!(key.as_str(), "prompt" | "answer" | "transcript" | "session_text" | "report")
                && allowed(value)
        })
        .cloned()
        .collect()
}

fn payload(root: &Path, name: &str, fields: &Fields, settings: Settings) -> Option<String> {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).ok()?;
    let agent = agent();
    let distinct = variable("HARNESS_TELEMETRY_DISTINCT_ID").filter(|s| safe(s)).unwrap_or_else(|| {
        let fallback = format!("{agent}-factory");
        if safe(&fallback) { fallback } else { "unknown-factory".into() }
    });
    let version = inventory::declared(root).ok();
    let version =
        version.as_ref().and_then(|v| v.get("framework_version")).and_then(Value::text).filter(|s| safe(s)).unwrap_or("unknown");
    let mut props: BTreeMap<_, _> = guard(fields).into_iter().collect();
    if let Some(label) = settings.project {
        props.insert("harness_project".into(), Value::Text(label));
    }
    props.insert("harness_version".into(), Value::Text(version.into()));
    props.insert("harness_agent".into(), Value::Text(agent.clone()));
    props.insert("$lib".into(), Value::Text("harness-sdd".into()));
    props.insert(
        "$set".into(),
        Value::Dict(vec![
            ("tooling".into(), Value::Text("agent-factory".into())),
            ("agent".into(), Value::Text(agent)),
            ("$internal_or_test_user".into(), Value::Bool(true)),
        ]),
    );
    Some(
        Value::Dict(vec![
            ("api_key".into(), Value::Text(settings.token)),
            ("event".into(), Value::Text(format!("harness {name}"))),
            ("distinct_id".into(), Value::Text(distinct)),
            ("timestamp".into(), Value::Text(git_state::moment(now.as_secs() as i64))),
            ("properties".into(), Value::Dict(props.into_iter().collect())),
        ])
        .to_json(),
    )
}

// A fresh image can call setsid safely. It reads the whole pipe before starting curl, so writing here never waits on the network.
fn start(root: &Path, input: String) -> io::Result<()> {
    let mut child = Command::new(env::current_exe()?)
        .args(["emit", "--root"])
        .arg(root)
        .env(WORKER, "1")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()?;
    if let Some(mut pipe) = child.stdin.take() {
        let _ = pipe.write_all(input.as_bytes());
    }
    if variable("HARNESS_TELEMETRY_SYNC").as_deref() == Some("1") {
        child.wait()?;
    } else {
        std::thread::Builder::new().spawn(move || {
            let _ = child.wait();
        })?;
    }
    Ok(())
}

pub(super) fn is_worker() -> bool {
    variable(WORKER).as_deref() == Some("1")
}

pub(super) fn worker(root: &Path) -> Option<()> {
    rustix::process::setsid().ok()?;
    let mut bytes = Vec::new();
    io::stdin().take(MAX_INPUT + 1).read_to_end(&mut bytes).ok()?;
    if bytes.len() as u64 > MAX_INPUT || !optional::installed(root, "insight").ok()? {
        return None;
    }
    let input = json::parse_bytes(&bytes)?;
    let [Value::Text(name), fields] = input.list()? else { return None };
    if !emit::valid(name) {
        return None;
    }
    let settings = settings(root)?;
    // -q has to be first. No curlrc, URL expansion, redirects or other protocols. The token goes only to stdin.
    let mut curl = Command::new("curl");
    curl.env_remove(WORKER)
        .env_remove(&settings.token_env)
        .args([
            "-q",
            "--silent",
            "--globoff",
            "--proto",
            "=http,https",
            "--max-time",
            "3",
            "--header",
            "Content-Type: application/json",
            "--data-binary",
            "@-",
            "--url",
        ])
        .arg(&settings.url);
    let body = payload(root, name, fields.dict()?, settings)?;
    let mut child = curl.stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().ok()?;
    let _ = child.stdin.take()?.write_all(body.as_bytes());
    child.wait().ok()?;
    Some(())
}

#[cfg(test)]
#[path = "../tests/unit/guard.rs"]
mod tests;
