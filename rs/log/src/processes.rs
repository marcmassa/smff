use std::collections::BTreeMap;
use std::env;
use std::path::PathBuf;
use std::process::Command;

use base::json::{Json, Value};

use crate::activity::{KEPT, append, before};
use crate::turn::Turn;

const FILE: &str = "processes.jsonl";

pub struct Start {
    pub folder: PathBuf,
    pub agent: String,
    pub at: Value,
    pub session: Value,
}

impl Start {
    pub fn keep(self, turn: &Turn) -> Option<()> {
        let parent = env::var("SMFF_HOOK_PARENT").ok()?.parse().ok()?;
        let cli = match self.agent.as_str() {
            "claude-code" => "claude",
            "unknown" | "node" | "bun" | "deno" | "python" | "python3" => return None,
            name => name,
        };
        let mut ps = Command::new("ps");
        ps.env("LC_ALL", "C").env("TZ", "UTC").args(["-axww", "-o", "pid=,ppid=,lstart=,comm="]);
        let bytes = turn.snapshot(&mut ps)?;
        let table = String::from_utf8_lossy(&bytes);
        let (pid, started) = identify(&table, parent, cli)?;
        let line = Value::Dict(vec![
            ("at".into(), self.at),
            ("agent".into(), Value::Text(self.agent)),
            ("session".into(), self.session),
            ("pid".into(), Value::Int(pid.into())),
            ("started".into(), Value::Text(started.into())),
        ]);
        append(&self.folder.join(FILE), line.to_json() + "\n", turn, Some(&before(KEPT))).ok()
    }
}

/// Follow only shells between the launcher and its CLI. A more distant CLI can be another session.
fn identify<'a>(table: &'a str, mut pid: u32, cli: &str) -> Option<(u32, &'a str)> {
    let mut rows = BTreeMap::new();
    for row in table.lines().filter(|row| !row.trim().is_empty()) {
        let (number, rest) = row.trim_start().split_once(char::is_whitespace)?;
        if rows.insert(number.parse::<u32>().ok()?, rest).is_some() {
            return None;
        }
    }
    while pid > 1 {
        let (parent, rest) = rows.remove(&pid)?.trim_start().split_once(char::is_whitespace)?;
        // C locale lstart is always 24 characters. Keep its spaces, also before a day of one digit.
        let (started, name) = rest.trim_start().split_at_checked(24)?;
        let name = name.strip_prefix(char::is_whitespace)?.trim().rsplit('/').next()?;
        if !matches!(name, "sh" | "bash" | "dash" | "zsh" | "fish" | "ksh") {
            return (name == cli && date(started)).then_some((pid, started));
        }
        pid = parent.parse().ok()?;
    }
    None
}

fn date(started: &str) -> bool {
    let parts: Vec<_> = started.split_ascii_whitespace().collect();
    let [week, month, day, time, year] = &parts[..] else { return false };
    let clock: Vec<_> = time.split(':').collect();
    let [hour, minute, second] = &clock[..] else { return false };
    let number = |word: &str| word.bytes().all(|n| n.is_ascii_digit());
    let two = |word: &str, max| word.len() == 2 && number(word) && word.parse::<u8>().is_ok_and(|n| n < max);
    ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].contains(week)
        && ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].contains(month)
        && number(day)
        && day.parse::<u8>().is_ok_and(|day| (1..=31).contains(&day))
        && year.len() == 4
        && number(year)
        && two(hour, 24)
        && two(minute, 60)
        && two(second, 60)
}

#[cfg(test)]
#[path = "../tests/unit/processes.rs"]
mod tests;
