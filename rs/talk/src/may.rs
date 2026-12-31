//! What a talk may do without asking.
use std::path::Path;

use base::error::{Found, wrong};
use base::json::Value;
use held::record::of;

use crate::may_codex::{only_reads, patches};
use crate::may_files::{reads, writes};

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum May {
    #[default]
    Read,
    Write,
    /// To write, and to run the checks of the project.
    Checks,
}

impl May {
    pub fn new(said: &str) -> Found<Self> {
        match said {
            "read" => Ok(Self::Read),
            "write" => Ok(Self::Write),
            "checks" => Ok(Self::Checks),
            _ => wrong("a talk may read, write or checks"),
        }
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Self::Read => "read",
            Self::Write => "write",
            Self::Checks => "checks",
        }
    }

    pub fn writes(self) -> bool {
        self != Self::Read
    }
}

/// What is done with a tool that an agent wants to use.
#[derive(Debug, PartialEq)]
pub enum Verdict {
    /// Its permission covers it.
    Pass,
    /// The person is asked, and is told why.
    Ask(String),
    /// With the reason, which the agent reads.
    No(String),
}

/// The tools that Claude Code gets. One that is not here is refused.
pub fn tools(may: May) -> &'static str {
    if may.writes() {
        "Read,Grep,Glob,AskUserQuestion,Agent,Edit,Write,NotebookEdit,Bash,WebFetch,WebSearch"
    } else {
        "Read,Grep,Glob,AskUserQuestion"
    }
}

/// What a sub-agent can be given. Its own permission, or a copy of the project, is refused.
const AGENT: [&str; 5] = ["description", "prompt", "subagent_type", "model", "run_in_background"];

/// What cannot be looked at is asked too.
pub fn told(why: Found<Option<String>>) -> Option<String> {
    why.unwrap_or_else(|error| Some(error.to_string()))
}

/// What a permission says of a tool: the same for the hook, which refuses, and for who follows, which answers.
pub fn may(may: May, root: &Path, tool: &str, input: &Value) -> Verdict {
    let more = |why: String| {
        if may.writes() {
            Verdict::Ask(why)
        } else {
            Verdict::No(format!("{why}, and this talk may only read its folder. The person can change what it may do"))
        }
    };
    let runs = || Verdict::Ask("a command runs as you".into());
    let Some(given) = input.dict() else { return Verdict::No(format!("SMFF does not understand what {tool} was given")) };
    match tool {
        "AskUserQuestion" => Verdict::Ask("the agent asks you".into()),
        "Read" | "Grep" | "Glob" => told(reads(root, tool, input)).map_or(Verdict::Pass, more),
        "Shell" => match of(input, "command").text() {
            Some(command) if only_reads(root, command) => Verdict::Pass,
            Some(_) if may.writes() => runs(),
            Some(_) => {
                more("this is more than one of ls, cat, head, tail, wc, grep, rg or sed -n alone, on files of the folder".into())
            }
            None => Verdict::No("SMFF does not understand this command, so it is refused".into()),
        },
        _ if !may.writes() => more(format!("{tool} can change something")),
        "Edit" | "Write" | "NotebookEdit" => told(writes(root, tool, input)).map_or(Verdict::Pass, Verdict::Ask),
        "Bash" if of(input, "command").text().is_some() => runs(),
        "Patch" => match patches(root, input) {
            Ok(why) => why.map_or(Verdict::Pass, Verdict::Ask),
            Err(why) => Verdict::No(why),
        },
        "WebFetch" | "WebSearch" => Verdict::Ask("it goes out to the network".into()),
        "Agent" | "Task" if given.iter().all(|(name, _)| AGENT.contains(&name.as_str())) => Verdict::Pass,
        _ => Verdict::No(format!("SMFF does not know {tool} with what it was given, so it is refused")),
    }
}

#[cfg(test)]
#[path = "../tests/unit/may.rs"]
mod tests;
