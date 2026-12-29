#[path = "mod.rs"]
pub mod probe;
mod worker;

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use checks::limits::{self, Pool};
use checks::{inputs, judge, turns};
use kernel::look;
use probe::{Ask, Give};
use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};

fn answer(name: &str, ask: &Ask) -> Found<Value> {
    Ok(match name {
        "judge.of" => judge::of(&ask.root()?, ask.text("running")?)?.program().give(),
        "look.seen" => look::seen(&ask.path("path")?)?.map(|m| m.len()).give(),
        "look.read" => {
            let Ok(limit) = u64::try_from(ask.number("limit")?) else { return wrong("negative read limit") };
            look::read(&ask.path("path")?, limit)?.as_deref().map(probe::ask::bytes).give()
        }
        "check_resources.lock_folder" => limits::lock_folder()?.give(),
        "check_resources.pool" => Pool::configured()?.name().give(),
        "check_resources.wait" => Pool::configured()?.wait()?.as_secs().give(),
        "check_resources.budgets" => turns::budgets()?.give(),
        "check_resources.stopped" => {
            let signal = match ask.text("signal")? {
                "INT" => SIGINT,
                "HUP" => SIGHUP,
                "TERM" => SIGTERM,
                _ => return wrong("unknown stop signal"),
            };
            turns::listen()?;
            assert_eq!(turns::stopped(), None);
            signal_hook::low_level::raise(signal)?;
            assert_eq!(turns::stopped(), Some(signal));
            signal_hook::low_level::raise(if signal == SIGINT { SIGTERM } else { SIGINT })?;
            return Err(Trouble::Stopped(turns::stopped().unwrap()));
        }
        "check_inputs.file_digest" => inputs::file_digest(&ask.path("path")?)?.give(),
        "check_inputs.paths_of" => inputs::paths_of(ask.value("check")?)?.give(),
        "check_inputs.input_digest" => inputs::input_digest(&ask.root()?, ask.value("check")?, &ask.texts("files")?)?.give(),
        "quality.stages_of" => inputs::stages_of(ask.value("check")?)?.give(),
        "quality.source_files" => inputs::source_files(&ask.root()?)?.give(),
        "quality.project_files" => inputs::project_files(&ask.root()?)?.give(),
        _ => return wrong(format!("the checks probe has no {name}")),
    })
}

fn main() -> std::process::ExitCode {
    worker::run(answer, None)
}
