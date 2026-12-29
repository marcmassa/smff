//! Read-only folder probes. Reject malformed page input before starting
//! anything, including a helper to canonicalize a path or to read the list.
use std::io::{self, Write};
use std::path::Path;
use std::process::{Command, ExitCode};

use crate::inspection::{Kind, Workers};
use crate::json::{Value, parse_bytes};
use crate::text::{path, strip, utf8, visible};
use crate::trouble::{Found, wrong};
use crate::values::dict;

const FIELDS: [&str; 11] = ["folder", "shown", "is", "of", "why", "left", "programs", "hooks", "command", "can", "place"];

fn written(text: &str) -> Result<String, &'static str> {
    let mut name = strip(text);
    if name.len() > 1 && name.starts_with(['\'', '"']) && name.as_bytes().last() == name.as_bytes().first() {
        name = &name[1..name.len() - 1];
    }
    if strip(name).is_empty() {
        return Err("empty");
    }
    if name.contains('\0') || utf8(name).is_none() {
        return Err("text");
    }
    if name.starts_with(r"\\")
        || matches!(name.as_bytes(), [letter, b':', tail @ ..]
        if letter.is_ascii_alphabetic() && matches!(tail, [] | [b'/' | b'\\', ..]))
    {
        return Err("windows");
    }
    let name = crate::changes::at_home(name);
    if name.starts_with('/') { Ok(name) } else { Err("relative") }
}

fn failed(name: Option<&str>, why: &str) -> Value {
    Value::Dict(
        FIELDS
            .into_iter()
            .map(|field| {
                let value = match field {
                    "shown" => name.map(|n| Value::Text(visible(n, false))).unwrap_or(Value::Null),
                    "why" => why.into(),
                    _ => Value::Null,
                };
                (field.into(), value)
            })
            .collect(),
    )
}

fn isolated(python: &Path, git: &Path, script: &str) -> io::Result<Command> {
    for (name, tool) in [("Python", python), ("Git", git)] {
        if !tool.is_file() {
            return Err(io::Error::other(format!("{name} is missing at {}. Please rebuild the panel", tool.display())));
        }
    }
    let mut command = Command::new(python);
    command.env_clear().current_dir("/").env("PATH", git.parent().unwrap());
    for name in ["HOME", "XDG_CONFIG_HOME"] {
        if let Some(value) = std::env::var_os(name) {
            command.env(name, value);
        }
    }
    command.args(["-I", "-B", "-S", "-c", script]);
    Ok(command)
}

pub(crate) fn helper(script: &str) -> io::Result<Command> {
    let mut command = isolated(Path::new(env!("PANEL_PYTHON")), Path::new(env!("PANEL_GIT")), script)?;
    command.arg(concat!(env!("CARGO_MANIFEST_DIR"), "/../.agents/lib"));
    Ok(command)
}

fn reader(text: &str, terminal: bool, kind: Kind) -> io::Result<Command> {
    let mut command = helper(concat!(include_str!("look.py"), "\ninspect_folder()"))?;
    command.arg(path(text));
    command.arg(if terminal { std::env::current_dir()? } else { Default::default() });
    command.arg(if kind == Kind::Search { "search" } else { "folder" });
    Ok(command)
}

/// The complete snapshot supersedes streamed candidates (a later clone
/// can change which folder represents the group). After a timeout, keep
/// the last heartbeat and the candidates already reported.
#[derive(Default)]
struct Search {
    found: Vec<Value>,
    copies: Vec<Value>,
    closed: Vec<Value>,
    last: Option<Value>,
    seen: Option<Value>,
}

impl Search {
    fn gather(&mut self, line: Value) {
        let destination = match line.get("to").and_then(Value::text) {
            Some("found") => &mut self.found,
            Some("copies") => &mut self.copies,
            Some("closed") => &mut self.closed,
            _ => {
                self.last = line.get("last").cloned();
                self.seen = line.get("seen").cloned();
                return;
            }
        };
        if let Value::Dict(items) = line
            && let Some((_, one)) = items.into_iter().find(|(k, _)| k == "one")
        {
            destination.push(one);
        }
    }

    fn finish(self, why: Option<&str>) -> Value {
        dict!("why" => why, "found" => self.found, "copies" => self.copies, "closed" => self.closed,
              "end" => "silent", "last" => self.last, "seen" => self.seen.unwrap_or(Value::Int(0)))
    }
}

#[derive(Default)]
pub struct Looks {
    workers: Workers,
}

impl Looks {
    pub fn stop(&self) {
        self.workers.stop();
    }

    pub fn answer(&self, asked: &Value) -> (u16, Value) {
        let refused = |why: &str| (409, dict!("why" => why));
        let Some([(what, Value::Text(text))]) = asked.dict() else { return refused("request") };
        let kind = match what.as_str() {
            "folder" => Kind::Folder,
            "search" => Kind::Search,
            _ => return refused("request"),
        };
        let name = match written(text) {
            Ok(name) => name,
            Err(why) if kind == Kind::Search => return (200, Search::default().finish(Some(why))),
            Err(why) => return (200, failed(None, why)),
        };
        match reader(text, false, kind) {
            Ok(command) => self.inspect(kind, &name, command),
            Err(error) => refused(&error.to_string()),
        }
    }

    fn inspect(&self, kind: Kind, name: &str, command: Command) -> (u16, Value) {
        let mut rows = Search::default();
        let mut answer = None;
        let done = self.workers.run(kind, command, kind.limit(), |line| {
            let value = parse_bytes(line).ok_or(io::ErrorKind::InvalidData)?;
            if kind == Kind::Search && value.get("end").is_none() && value.get("error").is_none() {
                rows.gather(value);
            } else {
                answer = Some(value);
            }
            Ok(())
        });
        let ended = match done {
            Err("incomplete") if kind == Kind::Search => return (200, rows.finish(None)),
            Err(why) => return (409, dict!("why" => why)),
            Ok(ended) => ended,
        };
        let reason = match answer {
            Some(value) => match value.get("error").and_then(Value::text) {
                Some(error) => visible(&format!("[FAIL] panel: {error}"), false),
                None => return (200, value),
            },
            None if ended => "system".to_string(),
            None => "slow".to_string(),
        };
        let result = match kind {
            Kind::Folder | Kind::Creation => failed(Some(name), &reason),
            Kind::Search => {
                let why = (reason != "slow" && rows.seen.is_none()).then_some(reason.as_str());
                rows.finish(why)
            }
        };
        (200, result)
    }
}

/// A program gets JSON as each line arrives. For a terminal the helper
/// formats the same record relative to the original working directory.
pub fn command(text: &str, search: bool, json: bool) -> Found<ExitCode> {
    let kind = if search { Kind::Search } else { Kind::Folder };
    let workers = Workers::default();
    #[cfg(unix)]
    workers.listen()?;
    let mut answer = None;
    let mut out = io::stdout().lock();
    let done = workers.run(kind, reader(text, !json, kind)?, kind.limit(), |line| {
        let value = parse_bytes(line).ok_or(io::ErrorKind::InvalidData)?;
        if json && value.get("error").is_none() {
            out.write_all(line)?;
            out.flush()?;
        }
        answer = Some(value);
        Ok(())
    });
    if let Some(signal) = workers.signal() {
        return Ok(ExitCode::from(128 + signal));
    }
    if done == Err("incomplete") && search && json {
        // Like panel_look.gathered, keep all complete rows before this marker.
        writeln!(out, r#"{{"end":"silent"}}"#)?;
        return Ok(ExitCode::SUCCESS);
    }
    if !done.map_err(|why| crate::error::Trouble::Other(why.into()))? {
        return wrong("slow");
    }
    let Some(answer) = answer else { return wrong("system") };
    if let Some(error) = answer.get("error").and_then(Value::text) {
        return wrong(error);
    }
    if !json {
        for line in answer.get("out").and_then(Value::list).unwrap_or_default() {
            writeln!(out, "{}", line.text().unwrap_or_default())?;
        }
        for line in answer.get("err").and_then(Value::list).unwrap_or_default() {
            writeln!(io::stderr(), "{}", line.text().unwrap_or_default())?;
        }
    }
    Ok(ExitCode::SUCCESS)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn missing_tools_explain_how_to_recover() {
        let gone = Path::new("/no-such-panel-tool");
        let python = Path::new(env!("PANEL_PYTHON"));
        let git = Path::new(env!("PANEL_GIT"));
        for (one, other, name) in [(gone, git, "Python"), (python, gone, "Git")] {
            let message = isolated(one, other, "").unwrap_err().to_string();
            assert!(message.contains(name) && message.contains("rebuild"), "{message}");
        }
    }

    #[cfg(unix)]
    #[test]
    fn reader_starts_isolated_at_the_root() {
        let python = Path::new(env!("PANEL_PYTHON"));
        let git = Path::new(env!("PANEL_GIT"));
        let code = r#"
import sys, os
print(sys.flags.isolated, sys.flags.no_site, os.getcwd(), 'CARGO_MANIFEST_DIR' in os.environ)
"#;
        assert!(std::env::var_os("CARGO_MANIFEST_DIR").is_some());
        let cmd = isolated(python, git, code).unwrap();
        let mut output = Vec::new();
        let result = Workers::default().run(Kind::Folder, cmd, Kind::Folder.limit(), |line| {
            output.extend_from_slice(line);
            Ok(())
        });
        assert_eq!(result, Ok(true));
        assert_eq!(output, b"1 1 / False\n");
    }

    #[cfg(unix)]
    #[test]
    fn a_search_past_the_pipe_limit_returns_the_rows_and_a_warning() {
        let code = r#"
import sys
print('{"last":"/good","seen":2}')
print('{"to":"found","one":{"folder":"/good"}}')
print('{"to":"closed","one":{"folder":"/closed"}}', flush=True)
for _ in range(64):
    sys.stdout.buffer.write(b'x' * 1048576)
"#;
        let command = isolated(Path::new(env!("PANEL_PYTHON")), Path::new(env!("PANEL_GIT")), code).unwrap();
        let (status, data) = Looks::default().inspect(Kind::Search, "/", command);
        assert_eq!(status, 200);
        assert_eq!(data.get("why"), Some(&Value::Null));
        assert_eq!(data.get("end"), Some(&"silent".into()));
        assert_eq!(data.get("last"), Some(&"/good".into()));
        assert_eq!(data.get("seen"), Some(&2i64.into()));
        for (rows, folder) in [("found", "/good"), ("closed", "/closed")] {
            assert_eq!(data.get(rows).unwrap().list().unwrap(), [dict!("folder" => folder)]);
        }
    }

    #[test]
    #[cfg(unix)]
    fn a_stalled_search_keeps_only_whole_lines() {
        let mut command = Command::new("/bin/sh");
        command.args([
            "-c",
            r#"printf '%s\n' '{"to":"found","one":{"folder":"/x"}}' '{"last":"/y","seen":7}'; printf 'cut'; /bin/sleep 15"#,
        ]);
        let mut rows = Search::default();
        let workers = Workers::default();
        let done = workers.run(Kind::Search, command, Duration::from_secs(1), |line| {
            rows.gather(parse_bytes(line).unwrap());
            Ok(())
        });
        assert_eq!(done, Ok(false));
        let said = rows.finish(None);
        assert_eq!(said.get("end"), Some(&"silent".into()));
        assert_eq!(said.get("last"), Some(&"/y".into()));
        assert_eq!(said.get("seen"), Some(&7i64.into()));
        assert_eq!(said.get("found").unwrap().list().unwrap().len(), 1);
    }
}
