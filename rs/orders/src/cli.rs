//! The agent CLIs that can get an order: the words that each one is given for a permission, and what its help must have for them.
//!
//! None of these words skips the permissions of a CLI, its sandbox or its trust of hooks. Only `program::Checked` starts one.
use std::ffi::OsString;
use std::path::Path;

use base::error::{Found, wrong};

use crate::help::has;
use crate::not;
use crate::place::random;
use crate::record::May;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Cli {
    Claude,
    Codex,
}

/// What a permission is for one CLI. An option of Claude that takes several values goes before another option, or is the last one.
pub struct Row {
    words: &'static str,
    /// The options and commands that the help must have, some with the value that it must take.
    needs: &'static str,
}

const CLAUDE: &str = "--print --session-id --resume --output-format=json";
const CLAUDE_READ: Row = Row {
    words: "--permission-mode plan --tools Read,Grep,Glob --strict-mcp-config --setting-sources user --disallowedTools mcp__*",
    needs: "--permission-mode=plan --tools --strict-mcp-config --disallowedTools --setting-sources=user",
};
const CLAUDE_WRITE: Row = Row {
    words: "--permission-mode acceptEdits --strict-mcp-config --disallowedTools mcp__*",
    needs: "--permission-mode=acceptEdits --strict-mcp-config --disallowedTools",
};
/// To write a new feature: no setting or hook of the project is loaded.
const CLAUDE_NEW: Row = Row {
    words: "--permission-mode acceptEdits --strict-mcp-config --setting-sources user --disallowedTools mcp__*",
    needs: "--permission-mode=acceptEdits --strict-mcp-config --disallowedTools --setting-sources=user",
};
const CODEX: &str = "--json --output-last-message resume";
// Nothing leaves the sandbox, by a rule or by an approval.
const CODEX_READ: Row = Row {
    words: "--sandbox read-only --ignore-rules -c approval_policy=\"never\"",
    needs: "--sandbox=read-only --ignore-rules --config",
};
const CODEX_WRITE: Row = Row {
    words: "--sandbox workspace-write --ignore-rules -c approval_policy=\"never\"",
    needs: "--sandbox=workspace-write --ignore-rules --config",
};

impl Cli {
    pub fn new(name: &str) -> Found<Self> {
        match name {
            "claude" => Ok(Self::Claude),
            "codex" => Ok(Self::Codex),
            _ => wrong(format!("{} is not a CLI that can get an order: claude or codex", base::text::quoted(name))),
        }
    }

    pub fn as_str(self) -> &'static str {
        if self == Self::Claude { "claude" } else { "codex" }
    }

    pub fn help(self) -> &'static [&'static str] {
        if self == Self::Claude { &["--help"] } else { &["exec", "--help"] }
    }

    fn needs(self) -> &'static str {
        if self == Self::Claude { CLAUDE } else { CODEX }
    }

    /// `new`: the order is of a new feature. One that only reads is never given more for it.
    pub fn row(self, may: May, new: bool) -> &'static Row {
        match (self, may, new) {
            (Self::Claude, May::Read, _) => &CLAUDE_READ,
            (Self::Claude, May::Write, false) => &CLAUDE_WRITE,
            (Self::Claude, May::Write, true) => &CLAUDE_NEW,
            (Self::Codex, May::Read, _) => &CODEX_READ,
            (Self::Codex, May::Write, _) => &CODEX_WRITE,
        }
    }

    /// What the help of a CLI does not have of all that a permission needs.
    pub fn lacks(self, row: &Row, said: &str) -> Vec<String> {
        let needs = self.needs().split(' ').chain(row.needs.split(' '));
        needs
            .map(|need| need.split_once('=').map_or((need, None), |(option, value)| (option, Some(value))))
            .filter(|(option, value)| !has(said, option, *value))
            .map(|(option, value)| value.map_or_else(|| option.into(), |value| format!("{option} {value}")))
            .collect()
    }

    /// The session of a new order; None for a CLI that gives its own.
    pub fn session(self) -> Found<Option<Session>> {
        if self == Self::Claude { Session::fresh().map(Some) } else { Ok(None) }
    }

    /// What goes after the program. `last`: where Codex leaves its last answer.
    pub(crate) fn words(self, row: &Row, talk: Talk, last: &Path) -> Found<Vec<OsString>> {
        let permission = row.words.split(' ').map(OsString::from);
        let mut words: Vec<OsString>;
        match self {
            Self::Claude => {
                let (option, session) = match talk {
                    Talk::Begins(Some(session)) => ("--session-id", session),
                    Talk::Goes(session) => ("--resume", session),
                    Talk::Begins(None) => return wrong("an order to claude begins with a session"),
                };
                words = ["-p", option, session.as_str(), "--output-format", "json"].map(OsString::from).into();
                words.extend(permission);
            }
            Self::Codex => {
                if !last.is_absolute() {
                    return not(last, "is not a whole path");
                }
                words = ["exec", "--json", "-o"].map(OsString::from).into();
                words.push(last.into());
                words.extend(permission);
                if let Talk::Goes(session) = talk {
                    words.extend(["resume", session.as_str()].map(OsString::from));
                }
                words.push("-".into());
            }
        }
        Ok(words)
    }
}

/// Whether an order begins what the CLI calls a session, or goes on with one.
#[derive(Clone, Copy, Debug)]
pub enum Talk<'a> {
    Begins(Option<&'a Session>),
    Goes(&'a Session),
}

/// The name of a session, which has the form of one: so it is never taken as an option.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Session(String);

impl Session {
    pub fn new(said: &str) -> Found<Self> {
        let sizes = said.split('-').map(str::len).eq([8, 4, 4, 4, 12]);
        if sizes && said.bytes().all(|byte| byte == b'-' || byte.is_ascii_hexdigit()) {
            Ok(Self(said.into()))
        } else {
            wrong(format!("{} is not the name of a session", base::text::quoted(said)))
        }
    }

    fn fresh() -> Found<Self> {
        let number = u128::from_be_bytes(random()?) & !(0xf << 76 | 0x3 << 62) | 0x4 << 76 | 0x2 << 62; // version 4
        let hex = format!("{number:032x}");
        Self::new(&[&hex[..8], &hex[8..12], &hex[12..16], &hex[16..20], &hex[20..]].join("-"))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}
