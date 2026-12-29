//! Only for the tests (`--features probe`): answers for one function of `kernel`, so that they ask it what they ask the Python.
//!
//! It reads `{"ask": "module.function", ...}` and writes `{"gave": ...}`, or `{"raised": ..., "kind": ...}` for an error. Bytes
//! are a text with a character for each one. `tests/rs_probe.py` is the other side.
mod ask;
mod files;
mod installed;
mod modules;
mod told;

use std::io::Read;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use kernel::{judge, look};

use ask::{Ask, Give};

fn judged(judge: &judge::Judge) -> Value {
    let kind = format!("{:?}", judge.kind()).to_lowercase();
    ask::dict([("root", judge.root().give()), ("program", judge.program().give()), ("kind", kind.give())])
}

fn answer(ask: &Ask) -> Found<Value> {
    let name = ask.text("ask")?;
    match name {
        "judge.of" => return Ok(judged(&judge::of(&ask.root()?, ask.text("running")?)?)),
        "judge.for_worktree" => {
            return Ok(judged(&judge::of(&ask.root()?, ask.text("running")?)?.for_worktree(&ask.path("worktree")?)?));
        }
        "judge.of_candidate" => {
            let kind = match ask.text("kind")? {
                "commit" => judge::Kind::Commit,
                "installation" => judge::Kind::Installation,
                _ => return wrong("unknown judge kind"),
            };
            let result = judge::of_candidate(&ask.root()?, &ask.path("start")?, &ask.bytes("answered")?, kind)?;
            return Ok(judged(&result));
        }
        "look.seen" => return Ok(look::seen(&ask.path("path")?)?.map(|m| m.len()).give()),
        "look.entry" => return Ok(look::entry(&ask.path("path")?)?.map(|m| m.is_symlink()).give()),
        "look.read" => {
            let Ok(limit) = u64::try_from(ask.number("limit")?) else { return wrong("negative read limit") };
            return Ok(look::read(&ask.path("path")?, limit)?.as_deref().map(ask::bytes).give());
        }
        _ => {}
    }
    [files::answer, modules::answer, installed::answer, told::answer]
        .iter()
        .find_map(|answer| answer(name, ask))
        .unwrap_or_else(|| wrong(format!("the probe has no {name}")))
}

fn main() {
    let mut said = Vec::new();
    std::io::stdin().read_to_end(&mut said).expect("the question can be read");
    let ask = Ask(parse_bytes(&said).expect("the question is JSON"));
    let found = match answer(&ask) {
        Ok(value) => vec![("gave".to_string(), value)],
        Err(why) => {
            let kind = match why {
                Trouble::Missing(_) => "missing",
                Trouble::Late(_) => "late",
                Trouble::Stopped(_) => "stopped",
                Trouble::Refused(_) => "refused",
                Trouble::Other(_) => "other",
            };
            vec![("raised".to_string(), why.to_string().give()), ("kind".to_string(), kind.give())]
        }
    };
    println!("{}", Value::Dict(found).to_json());
}
