//! What Claude Code is given so that nothing passes unseen: a hook before each tool, and rules that ask (`--settings`).
//!
//! The hook is this program, for one tool. It never waits for the person: it refuses, lets pass, or says nothing. Then the rules ask, and
//! who follows the talk answers. The rules ask also for what the hook lets pass: a rule of the person that allows is of no use here.
use std::io::Read;
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::Command;

use base::error::{Found, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::path;
use held::copies::resolved;
use held::record::{PLAY, dict, named, of, word};
use held::steps::since;

use crate::may::{May, Verdict, may};
use crate::may_checks::{Checks, RUNS};
use crate::may_words::words;

pub const GATE: &str = "--step=gate";
/// After each edit, for `checks`: the checks of the project that run then.
const EDITED: &str = "--step=edited";
/// Each tool by its name: with a rule for all of `Edit`, Claude Code was seen not to ask for `Write`.
const ASK: &str = "Bash PowerShell Monitor WebFetch WebSearch Edit Write NotebookEdit Read Grep Glob";
const LARGEST: u64 = 64_000_000;
const NOT: &str = "it was not started by a talk";
/// How it calls the permission that asks. With any other it would not.
pub const ASKS: [&str; 2] = ["default", "manual"];

/// `checks`: what they were when the talk began, if it may run them.
pub fn settings(may: May, root: &Path, checks: Option<String>) -> Found<String> {
    let me = std::process::id();
    let (exe, root) = (named(&std::env::current_exe()?).to_json(), named(root).to_json());
    let since = since(me.cast_signed())?;
    let edited = checks.map(|digest| {
        format!(
            r#", "PostToolUse": [{{"matcher": "Edit|Write|NotebookEdit", "hooks": [{{"type": "command", "command": {exe},
            "args": ["talk", "{EDITED}", {root}, "{digest}"], "timeout": 900}}]}}]"#
        )
    });
    // With its sandbox, a person can have let every command pass, and no rule for all of `Bash` would ask.
    let all = format!(
        r#"{{"disableAllHooks": false, "permissions": {{"ask": {}}}, "sandbox": {{"autoAllowBashIfSandboxed": false}},
        "hooks": {{"PreToolUse": [{{"matcher": "*", "hooks": [{{"type": "command", "command": {exe},
        "args": ["talk", "{GATE}", "{}", {root}, "{me}", "{since}"], "timeout": 10, "onFailure": "block"}}]}}]{}}}}}"#,
        Value::List(ASK.split(' ').map(word).collect()).to_json(),
        may.as_str(),
        edited.unwrap_or_default()
    );
    Ok(parse_bytes(all.as_bytes()).map_or_else(|| wrong("the settings are not JSON"), Ok)?.to_json())
}

/// The exit code of the hook. An error is a no too: with 2 the CLI refuses, and the agent reads why.
pub fn serve(args: &[String]) -> Option<Found<u8>> {
    let [step, rest @ ..] = args else { return None };
    if step == EDITED {
        return Some(edited(rest));
    }
    (step == GATE).then(|| {
        match judged(rest) {
            Ok(Verdict::Ask(_)) => (),
            Ok(Verdict::Pass) => said("allow", "the permission of the talk covers it"),
            Ok(Verdict::No(why)) => said("deny", &why),
            Err(error) => {
                eprintln!("SMFF could not look at this, so it is refused: {error}");
                return Ok(2);
            }
        }
        Ok(0)
    })
}

/// `on-edit`, while the checks are those of the beginning: another one is of the agent, and nobody allowed it.
fn edited(args: &[String]) -> Found<u8> {
    let [root, digest] = args else { return wrong(NOT) };
    let root = path(root);
    if Checks::now(&root)?.digest() == *digest {
        return Err(Command::new("bash").arg(root.join(RUNS)).args(["on-edit", "--hook-input"]).exec().into());
    }
    let why = "The checks of the project changed since the talk began, so SMFF did not run them after this edit";
    print([("hookEventName", "PostToolUse"), ("additionalContext", why)]);
    Ok(0)
}

fn said(decision: &str, why: &str) {
    print([("hookEventName", "PreToolUse"), ("permissionDecision", decision), ("permissionDecisionReason", why)]);
}

fn print<const N: usize>(said: [(&str, &str); N]) {
    println!("{}", dict([("hookSpecificOutput", dict(said.map(|(name, said)| (name, word(said)))))]).to_json());
}

fn judged(args: &[String]) -> Found<Verdict> {
    let [said, root, pid, began] = args else { return wrong(NOT) };
    let (allowed, root) = (May::new(said)?, path(root));
    let mut bytes = Vec::new();
    std::io::stdin().take(LARGEST).read_to_end(&mut bytes)?;
    let Some(asked) = parse_bytes(&bytes) else { return wrong("what the CLI said is not JSON") };
    let (Ok(pid), Ok(began)) = (pid.parse(), began.parse::<i64>()) else { return wrong(NOT) };
    if since(pid).map_or(true, |now| (now - began).abs() > PLAY) {
        return wrong("nobody follows this talk any more");
    }
    let Some(tool) = of(&asked, "tool_name").text() else { return wrong("the CLI did not say which tool") };
    match of(&asked, "permission_mode") {
        Value::Null => (),
        Value::Text(mode) if ASKS.contains(&mode.as_str()) => (),
        _ => return Ok(Verdict::No("this works with a permission that does not ask, so it is refused".into())),
    }
    let input = of(&asked, "tool_input");
    // The person is told that a command runs in the folder of the talk, so there it runs.
    if of(&asked, "cwd").text().is_none_or(|now| resolved(&path(now)) != resolved(&root)) {
        let back = of(input, "command").text().and_then(words).filter(|_| tool == "Bash");
        if !back.is_some_and(|back| back[0] == "cd" && back.len() == 2 && path(&back[1]) == root) {
            let why = format!("SMFF works only from {}. Go back with cd alone, and use whole paths", root.display());
            return Ok(Verdict::No(why));
        }
    }
    Ok(may(allowed, &root, tool, input))
}
