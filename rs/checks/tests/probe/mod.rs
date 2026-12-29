//! The kernel probe's wire format. Keep each example in its unit so probes cannot introduce production dependencies.
use std::io::Read;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};

#[path = "../../../kernel/tests/probe/ask.rs"]
pub mod ask;
pub use ask::{Ask, Give};

fn question(answer: fn(&str, &Ask) -> Found<Value>) -> Found<Value> {
    let mut bytes = Vec::new();
    std::io::stdin().read_to_end(&mut bytes)?;
    let Some(value) = parse_bytes(&bytes) else { return wrong("the question is not JSON") };
    let ask = Ask(value);
    answer(ask.text("ask")?, &ask)
}

pub fn run(answer: fn(&str, &Ask) -> Found<Value>) {
    let said = match question(answer) {
        Ok(value) => ask::dict([("gave", value)]),
        Err(error) => {
            let kind = match error {
                Trouble::Missing(_) => "missing",
                Trouble::Late(_) => "late",
                Trouble::Stopped(_) => "stopped",
                Trouble::Refused(_) => "refused",
                Trouble::Other(_) => "other",
            };
            ask::dict([("raised", error.to_string().give()), ("kind", kind.give())])
        }
    };
    println!("{}", said.to_json());
}
