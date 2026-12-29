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
        "proof_code.main_line" => proofs::code::main_line(&ask.root()?)?.give(),
        "proof_code.code" => proofs::code::code(&ask.root()?, ask.maybe_text("commit"))?.give(),
        "proof_code.listed" => {
            let most = ask.maybe("most").map(|_| ask.number("most")).transpose()?.unwrap_or(3);
            let Ok(most) = usize::try_from(most) else { return wrong("negative most") };
            proofs::code::listed(&ask.texts("names")?, most)?.give()
        }
        _ => return wrong(format!("the proofs probe has no {name}")),
    })
}
