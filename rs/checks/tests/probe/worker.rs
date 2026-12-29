//! A probe can be its own current_exe. Dispatch the child before touching its stdin or stdout.
use std::env;
use std::process::ExitCode;

use base::error::{Found, wrong};
use base::json::Value;
use checks::turns;

use crate::probe::{self, Ask};

type Serve = fn(&str, &[String], Option<&str>) -> Option<Found<u8>>;

pub fn run(answer: fn(&str, &Ask) -> Found<Value>, planner: Option<Serve>) -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).map(|arg| base::text::from_os(&arg)).collect();
    let Some((command, rest)) = args.split_first() else {
        probe::run(answer);
        return ExitCode::SUCCESS;
    };
    let result = match rest.split_first() {
        Some((mode, argv)) if command == turns::WORKER && mode == "setsid" => turns::session(argv),
        _ => planner
            .and_then(|serve| serve(command, rest, option_env!("SMFF_SOURCE")))
            .unwrap_or_else(|| wrong("unsupported probe command")),
    };
    checks::exit_code(result).into()
}
