#[path = "../../../checks/tests/probe/mod.rs"]
pub mod probe;

use base::error::{Found, wrong};
use base::json::Value;
use probe::{Ask, Give};

fn main() {
    probe::run(answer);
}

fn answer(name: &str, ask: &Ask) -> Found<Value> {
    Ok(match name {
        "workflow_check.check_repository" => {
            let judge = proofs::judge::of(&ask.root()?, ask.text("running")?)?;
            flow::check::check_repository(&judge)?.give()
        }
        _ => return wrong(format!("the flow probe has no {name}")),
    })
}
