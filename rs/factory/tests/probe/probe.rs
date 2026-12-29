#[path = "../../../checks/tests/probe/mod.rs"]
pub mod probe;
#[path = "../../../checks/tests/probe/worker.rs"]
mod worker;

use base::error::{Found, wrong};
use base::json::Value;
use probe::{Ask, Give};

fn main() -> std::process::ExitCode {
    worker::run(answer, None)
}

fn answer(name: &str, ask: &Ask) -> Found<Value> {
    Ok(match name {
        "verify.passed" => {
            let judge = proofs::judge::of(&ask.root()?, ask.text("running")?)?;
            factory::verify::passed(&judge, ask.maybe_text("rev").unwrap_or("HEAD"))?.give()
        }
        _ => return wrong(format!("the factory probe has no {name}")),
    })
}
