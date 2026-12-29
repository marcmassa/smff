#[path = "../../../checks/tests/probe/mod.rs"]
pub mod probe;
#[path = "../../../checks/tests/probe/worker.rs"]
mod worker;

use base::error::{Found, wrong};
use base::json::Value;
use probe::{Ask, Give};

fn main() -> std::process::ExitCode {
    worker::run(answer, Some(pace::serve))
}

fn answer(name: &str, ask: &Ask) -> Found<Value> {
    Ok(match name {
        "check_plan.validate" => match pace::plan::wrong(ask.list("checks")?)? {
            Some(reason) => return wrong(reason),
            None => ().give(),
        },
        _ => return wrong(format!("the pace probe has no {name}")),
    })
}
