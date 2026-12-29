//! What the person asks for in the command line, with the forms that `argparse` takes: `--port 1`, `--port=1` and `--po 1`.
use crate::text::quoted;

pub const USAGE: &str = "usage: panel [-h] [--port PORT | --add FOLDER [FOLDER ...] |
             --remove FOLDER [FOLDER ...] | --find FOLDER | --look FOLDER]
             [--json]";
pub const HELP: &str = "
A local page that shows your projects.

options:
  -h, --help            show this help message and exit
  --port PORT           serve at this port, or fail when it is taken (default:
                        from 4747)
  --add FOLDER [FOLDER ...]
                        add projects to the list
  --remove FOLDER [FOLDER ...]
                        take projects out of the list
  --find FOLDER         print the projects under a folder
  --look FOLDER         say what a folder is
  --json                the same for a program";

#[derive(Clone, Debug, PartialEq)]
pub enum Work {
    Help,
    Serve(Option<u16>),
    Add(Vec<String>),
    Remove(Vec<String>),
    Find(String),
    Look(String),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Arguments {
    pub work: Work,
    pub json: bool,
    /// The folder that the panel starts from.
    pub root: String,
    /// The checkout of the framework, when this program is in no one.
    pub home: Option<String>,
}

const NAMES: [&str; 9] = ["--help", "--root", "--home", "--port", "--add", "--remove", "--find", "--look", "--json"];

/// Whether an argument is an option, and not a folder.
fn is_option(said: &str) -> bool {
    let is_number = |said: &str| !said.is_empty() && said.bytes().all(|one| one.is_ascii_digit() || one == b'.');
    said.len() > 1 && said.starts_with('-') && !said.contains(' ') && !is_number(&said[1..])
}

/// The option that a name, or the beginning of only one, names; and the value that it brings.
fn named(said: &str) -> Result<(&'static str, Option<&str>), String> {
    let (name, value) = said.split_once('=').map_or((said, None), |(name, value)| (name, Some(value)));
    if name == "-h" {
        return Ok(("--help", value));
    }
    let known: Vec<&str> = NAMES.into_iter().filter(|known| *known == name).collect();
    let found = if known.is_empty() && name.len() > 2 {
        NAMES.into_iter().filter(|known| known.starts_with(name)).collect()
    } else {
        known
    };
    match found[..] {
        [one] => Ok((one, value)),
        [] => Err(format!("unrecognized arguments: {said}")),
        _ => Err(format!("ambiguous option: {said} could match {}", found.join(", "))),
    }
}

fn port(said: &str) -> Result<u16, String> {
    let number: i64 = said.trim().parse().map_err(|_| format!("argument --port: invalid int value: {}", quoted(said)))?;
    u16::try_from(number).map_err(|_| "--port goes from 0 to 65535".into())
}

pub fn arguments(all: &[String]) -> Result<Arguments, String> {
    let mut found = Arguments { work: Work::Serve(None), json: false, root: ".".into(), home: None };
    let (mut chosen, mut left): (Option<&str>, _) = (None, all.iter().peekable());
    while let Some(said) = left.next() {
        if !is_option(said) {
            return Err(format!("unrecognized arguments: {said}"));
        }
        let (name, value) = named(said)?;
        if name == "--help" {
            return Ok(Arguments { work: Work::Help, ..found });
        }
        if name == "--json" {
            if let Some(extra) = value {
                return Err(format!("argument --json: ignored explicit argument {}", quoted(extra)));
            }
            found.json = true;
            continue;
        }
        if !matches!(name, "--root" | "--home") {
            if let Some(before) = chosen.filter(|before| *before != name) {
                return Err(format!("argument {name}: not allowed with argument {before}"));
            }
            chosen = Some(name);
        }
        let is_many = matches!(name, "--add" | "--remove");
        let mut values: Vec<String> = value.into_iter().map(str::to_string).collect();
        while value.is_none() && (is_many || values.is_empty()) {
            let Some(next) = left.next_if(|next| !is_option(next)) else { break };
            values.push(next.clone());
        }
        let Some(first) = values.first().cloned() else {
            return Err(format!("argument {name}: expected {}", if is_many { "at least one argument" } else { "one argument" }));
        };
        match name {
            "--root" => found.root = first,
            "--home" => found.home = Some(first),
            "--port" => found.work = Work::Serve(Some(port(&first)?)),
            "--add" => found.work = Work::Add(values),
            "--remove" => found.work = Work::Remove(values),
            "--look" => found.work = Work::Look(first),
            _ => found.work = Work::Find(first),
        }
    }
    if found.json && !matches!(found.work, Work::Look(_) | Work::Find(_)) {
        return Err("--json goes with --look or --find".into());
    }
    Ok(found)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn of(said: &str) -> Result<Work, String> {
        let said: Vec<String> = said.split_whitespace().map(str::to_string).collect();
        arguments(&said).map(|found| found.work)
    }

    #[test]
    fn each_form_of_an_option_is_known() {
        let two = || vec!["a".to_string(), "b".to_string()];
        assert_eq!(
            (of(""), of("--port 0"), of("--po=80")),
            (Ok(Work::Serve(None)), Ok(Work::Serve(Some(0))), Ok(Work::Serve(Some(80))))
        );
        assert_eq!((of("--add a b"), of("--rem a b --root x")), (Ok(Work::Add(two())), Ok(Work::Remove(two()))));
        assert_eq!((of("--find=a"), of("-h"), of("--add --help")), (Ok(Work::Find("a".into())), Ok(Work::Help), of("--add")));
    }

    #[test]
    fn what_is_not_known_is_an_error() {
        for (said, why) in [
            ("a", "unrecognized arguments: a"),
            ("--x", "unrecognized arguments: --x"),
            ("--port", "argument --port: expected one argument"),
            ("--add", "argument --add: expected at least one argument"),
            ("--port x", "argument --port: invalid int value: 'x'"),
            ("--port 65536", "--port goes from 0 to 65535"),
            ("--port -1", "--port goes from 0 to 65535"),
            ("--port 1 --add a", "argument --add: not allowed with argument --port"),
            ("--r a", "ambiguous option: --r could match --root, --remove"),
        ] {
            assert_eq!(of(said), Err(why.into()), "{said}");
        }
    }
}
