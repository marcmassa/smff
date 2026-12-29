//! Only in a private copy of factory: one commit, as the queue of phase 21 will ask for it.
use std::env;
use std::io::stdout;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use base::error::{Found, Trouble};
use base::text::from_os;
use factory::verify::{Caller, passed, run};

fn answer(args: &[&str], running: &str) -> Found<i32> {
    let here = Path::new(".");
    if args[0] == "passed" {
        let judge = proofs::judge::of(here, running)?;
        let (well, why) = passed(&judge, args.get(1).unwrap_or(&"HEAD"))?;
        println!("{why}");
        return Ok(if well { 0 } else { 1 });
    }
    checks::turns::listen()?;
    let root = env::var_os("VERIFY_ROOT").map_or(here.into(), PathBuf::from);
    let fresh = args.contains(&"--fresh");
    let rev = args[1..].iter().find(|arg| !arg.starts_with("--")).unwrap_or(&"HEAD");
    run(&Caller::new(here, running, &root)?, rev, fresh, &[&log::Activity], &mut stdout())
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).map(|arg| from_os(&arg)).collect();
    let args: Vec<_> = args.iter().map(String::as_str).collect();
    let running = env::var("HARNESS_TEST_RUNNING").unwrap_or("a".repeat(64));
    match answer(&args, &running) {
        Ok(code) => ExitCode::from(code as u8),
        Err(error @ Trouble::Stopped(_)) => ExitCode::from(checks::exit_code(Err(error))),
        Err(error) => {
            eprintln!("[FAIL] verify: {error}");
            ExitCode::from(2)
        }
    }
}
