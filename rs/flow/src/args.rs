//! The two argparse passes in workflow_cli.py. Keep declaration order for
//! abbreviations, required arguments, usage and help.
use std::collections::BTreeMap;

use base::chars::digit;
use base::text::{quoted, strip};

use crate::ops::COMMAND_EVENTS;

pub(super) type Options<'a> = BTreeMap<&'static str, &'a str>;
type Field = (&'static str, bool, &'static str);
const FEATURE: Field = ("--feature-id", true, "");
const ROLE: Field = ("--role", false, "policy role; required when team_policy is active");
const EVIDENCE: Field = ("--evidence-ref", true, "");
const EVENT: Field = ("--event", true, "");
const HELP: Field = ("--help", false, "show this help message and exit");
const AUTHOR: Field = ("--authorized-by", true, "policy role of the deciding human");
const OWNER: Field = ("--owner", true, "");
const BRANCH: Field = ("--branch", false, "");
const TREE: Field = ("--worktree", false, "");
const REASON: Field = ("--reason", true, "");
const REQUIREMENT: Field = ("--requirement", true, "");
const SOURCE: Field = ("--source", true, "");
const PROGRAM: &str = "workflow_cli.py";
const COMMANDS: &str = "{digest,validate,transition,approve,review,run-hook,recover,check} ...";

const TEAM: &str = "init,scope-change,evidence,evidence-remove,run-checks,rollback,claim,reassign,handoff,resume,migrate-session";

fn allowed(name: &str, key: &str) -> &'static [&'static str] {
    match key {
        "--event" if name == "run-hook" => &COMMAND_EVENTS,
        "--reapproval" => &["required", "not-required"],
        "--kind" => &["automated", "manual"],
        "--result" => &["passed", "failed", "reviewed"],
        _ => &[],
    }
}

fn fields(name: &str) -> &'static [Field] {
    match name {
        "digest" => &[HELP, ("--spec-dir", true, "")],
        "validate" | "transition" => &[HELP, FEATURE, ("--target", true, ""), ("--revision", false, ""), ("--reason", false, "")],
        "approve" => &[
            HELP,
            FEATURE,
            ("--reviewer", true, "declared human reviewer"),
            ROLE,
            EVIDENCE,
            ("--spec-digest", false, "of the text that was read (`spec-digest` prints it): another is not approved"),
            ("--pull-request", false, "repository mode: the pull request the provider review is on"),
        ],
        "review" => &[
            HELP,
            FEATURE,
            ("--decision", true, "approved, changes_requested or, without a team policy, waived"),
            ("--reviewer", true, "who reviewed it, or the owner who waives it"),
            ("--evidence-ref", true, "where they said it"),
            ("--reason", false, "why it is waived"),
            ("--revision", false, "the branch or the commit with the work, when no branch has the name of the feature"),
            ("--only-records", false, "the work changes no code"),
            ROLE,
            ("--acceptance-evidence", false, "of lightweight work, when team_policy is active"),
        ],
        "run-hook" => &[HELP, FEATURE, EVENT],
        "recover" => &[HELP, FEATURE, EVENT, AUTHOR, EVIDENCE],
        "check" => &[HELP],
        "init" => &[
            HELP,
            FEATURE,
            OWNER,
            BRANCH,
            TREE,
            ("--dependency", false, ""),
            ("--scope", false, ""),
            ("--risk-rationale", false, ""),
            ("--author-role", false, ""),
            ("--no-high-risk", false, "the classifying human states that no high-risk flag applies"),
            ("--classified-by", false, "policy scope role of the classifying human"),
            ("--classification-ref", false, "reference to the classification decision"),
        ],
        "scope-change" => {
            &[HELP, FEATURE, REASON, ("--authorized-by", true, ""), ("--affected-control", true, ""), ("--reapproval", true, "")]
        }
        "evidence" => &[
            HELP,
            FEATURE,
            REQUIREMENT,
            ("--kind", true, ""),
            SOURCE,
            ("--result", true, ""),
            ("--check-command", false, ""),
            ("--reviewer", false, ""),
            ("--reviewer-role", false, ""),
        ],
        "evidence-remove" => &[HELP, FEATURE, REQUIREMENT, SOURCE, REASON],
        "run-checks" | "migrate-session" => &[HELP, FEATURE],
        "rollback" => &[HELP, AUTHOR, EVIDENCE],
        "claim" => &[HELP, FEATURE, OWNER],
        "reassign" => &[HELP, FEATURE, ("--new-owner", true, ""), REASON, AUTHOR, EVIDENCE, BRANCH, TREE],
        "handoff" => &[
            HELP,
            FEATURE,
            ("--objective", true, ""),
            ("--changes", true, ""),
            ("--checks", true, ""),
            ("--pending", true, ""),
            ("--next-action", true, ""),
        ],
        "resume" => &[HELP, FEATURE, OWNER, BRANCH, TREE],
        _ => unreachable!(),
    }
}

fn label(name: &str, key: &str) -> String {
    match key {
        "--help" => "-h, --help".into(),
        "--only-records" | "--no-high-risk" => key.into(),
        _ if !allowed(name, key).is_empty() => format!("{key} {{{}}}", allowed(name, key).join(",")),
        _ => format!("{key} {}", key[2..].to_uppercase().replace('-', "_")),
    }
}

fn width() -> usize {
    std::env::var("COLUMNS").ok().and_then(|v| v.parse::<usize>().ok()).filter(|n| *n > 0).unwrap_or(80).saturating_sub(2)
}

fn usage(name: &str) -> String {
    let parts = fields(name).iter().map(|&(key, required, _)| match key {
        "--help" => "[-h]".into(),
        _ if required => label(name, key),
        _ => format!("[{}]", label(name, key)),
    });
    wrap(format!("usage: {PROGRAM} {name}"), parts, "")
}

// argparse starts the positional group on its own line if the entire
// invocation does not fit. Its two outer parsers share the same program.
fn wrap(prog: String, parts: impl Iterator<Item = String>, positional: &str) -> String {
    let width = width();
    let mut line = prog.clone();
    let mut out = String::new();
    let short = prog.len() * 4 <= width.saturating_mul(3);
    let indent = " ".repeat(if short { prog.len() + 1 } else { 7 });
    let mut has_part = false;
    for part in parts {
        if (has_part || short) && line.len() + 1 + part.len() > width || !short && line == prog {
            out.push_str(&line);
            out.push('\n');
            line.clone_from(&indent);
            has_part = false;
        }
        if has_part || line == prog {
            line.push(' ');
        }
        line.push_str(&part);
        has_part = true;
    }
    if !positional.is_empty() {
        if line.len() + 1 + positional.len() > width || short && !out.is_empty() {
            line.push('\n');
            line.push_str(&indent);
        } else {
            line.push(' ');
        }
        line.push_str(positional);
    }
    out + &line
}

pub(super) fn help(name: &str) -> String {
    let mut lines = vec![format!("{}\n\noptions:", usage(name))];
    let longest = fields(name).iter().map(|f| label(name, f.0).len()).max().unwrap();
    let width = width();
    let column = (longest + 4).min(24).min(width.saturating_sub(20).max(4));
    let width = width.max(column + 11);
    let indent = " ".repeat(column);
    for &(key, _, doc) in fields(name) {
        let mut line = format!("  {}", label(name, key));
        if !doc.is_empty() {
            if line.len() + 2 > column {
                lines.push(std::mem::take(&mut line));
            }
            line.push_str(&indent[line.len()..]);
            for word in doc.split_whitespace() {
                if line.len() > column && line.len() + 1 + word.len() > width {
                    if let Some((head, tail)) = word.split_once('-')
                        && line.len() + 2 + head.len() <= width
                    {
                        lines.push(format!("{line} {head}-"));
                        line = format!("{indent}{tail}");
                        continue;
                    }
                    lines.push(line);
                    line = indent.clone();
                }
                if line.len() > column {
                    line.push(' ');
                }
                line.push_str(word);
            }
        }
        lines.push(line);
    }
    lines.join("\n")
}

// As in argparse, "-" and negative numbers are values. An unknown option
// containing a space is a value too, unless the part before '=' matched.
fn value(word: &str, fields: &[Field]) -> bool {
    let Some(rest) = word.strip_prefix('-') else { return true };
    if rest.is_empty() || rest.strip_prefix('.').unwrap_or(rest).chars().next().and_then(digit).is_some() {
        return true;
    }
    let key = word.split_once('=').map_or(word, |(key, _)| key);
    word.contains(' ')
        && !(word.starts_with("-h") && fields.contains(&HELP))
        && !(key.starts_with("--") && fields.iter().any(|f| f.0.starts_with(key)))
}

fn integer(s: &str) -> bool {
    let s = strip(s);
    let mut digits = 0;
    let mut after_digit = false;
    for c in s.strip_prefix(['+', '-']).unwrap_or(s).chars() {
        if digit(c).is_some() {
            digits += 1;
            after_digit = true;
        } else if c == '_' && after_digit {
            after_digit = false;
        } else {
            return false;
        }
    }
    after_digit && digits <= 4300
}

fn root_option(word: &str) -> bool {
    word.starts_with("--") && word.len() > 2 && "--root".starts_with(word)
}

// The dispatcher has already consumed the command. Reserve its first --root
// for the path bootstrap places BEFORE the subparser. Never let a user-supplied
// second root replace that path. The preliminary parse scans even past --help.
pub(super) fn project(args: &[String]) -> Result<(&str, &[String]), String> {
    for (i, word) in args.iter().take_while(|s| *s != "--").enumerate() {
        if root_option(word) && !args.get(i + 1).is_some_and(|s| value(s, &[("--root", false, "")])) {
            let usage = wrap(format!("usage: {PROGRAM}"), std::iter::once("[--root ROOT]".into()), "[command]");
            return Err(format!("{usage}\n{PROGRAM}: error: argument --root: expected one argument"));
        }
    }
    if let Some(first) = args.first() {
        if let Some(root) = first.strip_prefix("--root=") {
            return Ok((root, &args[1..]));
        }
        if first == "--root" {
            return Ok((&args[1], &args[2..]));
        }
    }
    Ok((".", args))
}

fn extra(name: &str, words: &[&str]) -> String {
    let list = if TEAM.split(',').any(|item| item == name) {
        COMMANDS.replace('}', &format!(",{TEAM}}}"))
    } else {
        COMMANDS.to_string()
    };
    let usage = wrap(format!("usage: {PROGRAM}"), ["[-h]".into(), "[--root ROOT]".into()].into_iter(), &list);
    format!("{usage}\n{PROGRAM}: error: unrecognized arguments: {}", words.join(" "))
}

pub(super) fn parse<'a>(name: &str, argv: &'a [String]) -> Result<Option<(&'a str, Options<'a>)>, String> {
    let (root, args) = project(argv)?;
    let fields = fields(name);
    let error = |why: String| format!("{}\n{PROGRAM} {name}: error: {why}", usage(name));
    let mut options = Options::new();
    let mut unknown = vec![];
    let mut words = args.iter().map(String::as_str);
    while let Some(word) = words.next() {
        if word == "--" {
            unknown.push(word);
            unknown.extend(words);
            break;
        }
        let (key, explicit) = word.split_once('=').map_or((word, None), |(k, v)| (k, Some(v)));
        let option = if let Some(field) = fields.iter().find(|f| f.0 == key) {
            field.0
        } else {
            let hits: Vec<_> = fields.iter().map(|f| f.0).filter(|k| key.starts_with("--") && k.starts_with(key)).collect();
            match hits.as_slice() {
                [] if word.starts_with("-h") => "--help",
                [] => {
                    unknown.push(word);
                    continue;
                }
                [one] => *one,
                _ => return Err(error(format!("ambiguous option: {word} could match {}", hits.join(", ")))),
            }
        };
        let invalid = |why: String| error(format!("argument {option}: {why}"));
        if option == "--help" {
            if let Some(v) = explicit.filter(|_| key == "-h" || key.starts_with("--")) {
                return Err(error(format!("argument -h/--help: ignored explicit argument {}", quoted(v))));
            }
            return Ok(None);
        }
        if matches!(option, "--only-records" | "--no-high-risk") {
            if let Some(v) = explicit {
                return Err(invalid(format!("ignored explicit argument {}", quoted(v))));
            }
            options.insert(option, "");
            continue;
        }
        let Some(v) = explicit.or_else(|| words.next().filter(|v| value(v, fields))) else {
            return Err(invalid("expected one argument".into()));
        };
        if option == "--pull-request" && !integer(v) {
            return Err(invalid(format!("invalid int value: {}", quoted(v))));
        }
        let values = allowed(name, option);
        if !values.is_empty() && !values.contains(&v) {
            let options = values.iter().map(|s| quoted(s)).collect::<Vec<_>>().join(", ");
            return Err(invalid(format!("invalid choice: {} (choose from {options})", quoted(v))));
        }
        options.insert(option, v);
    }
    let missing: Vec<_> = fields.iter().filter(|f| f.1 && !options.contains_key(f.0)).map(|f| f.0).collect();
    if !missing.is_empty() {
        return Err(error(format!("the following arguments are required: {}", missing.join(", "))));
    }
    if !unknown.is_empty() {
        return Err(extra(name, &unknown));
    }
    Ok(Some((root, options)))
}
