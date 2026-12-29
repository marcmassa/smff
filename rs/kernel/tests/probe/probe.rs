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

use ask::{Ask, Give};

fn answer(ask: &Ask) -> Found<Value> {
    let name = ask.text("ask")?;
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
                Trouble::Refused(_) => "refused",
                Trouble::Other(_) => "other",
            };
            vec![("raised".to_string(), why.said().give()), ("kind".to_string(), kind.give())]
        }
    };
    println!("{}", Value::Dict(found).to_json());
}
