//! Only in the unswitched test program. Keep policy and verification out of argv.
use std::env;
use std::io::{self, Write};

use base::error::{Found, Trouble};
use base::text::path;

pub fn services() -> flow::Services<'static> {
    flow::Services { verified: &factory::Verifier, policy: &flow::NoTeam, listeners: &[&log::Activity] }
}

// Only planner entries inherit the turn, even on a cache hit. Suggestions
// need no turn. A verification starts its own with the inherited session removed.
fn stopped(command: &str, args: &[String]) -> Option<u8> {
    let (prefix, code) = match command {
        "check-turn" => ("[FAIL] check resources: ", 2),
        "project-checks" => ("[FAIL] project-checks (required): ", 1),
        "phase-checks" | "on-edit" => ("[FAIL] continuous checks: ", 1),
        _ => return None,
    };
    let error = checks::turns::within(env::var_os(checks::limits::SESSION).as_deref()).err()?;
    let _ = writeln!(io::stderr(), "{prefix}{}", error.why());
    if command == "on-edit" && args.iter().any(|a| a.len() > 3 && "--reply-json".starts_with(a.split('=').next().unwrap_or(a))) {
        let _ = writeln!(io::stdout(), "{{}}");
        return Some(0);
    }
    Some(code)
}

pub fn enter(command: &str, args: &[String], serve: impl FnOnce(&[String]) -> Option<Found<u8>>) -> Option<u8> {
    if let Some(code) = stopped(command, args) {
        return Some(code);
    }
    // A failed proof-run must revoke the pass first, even during an update.
    // Once revoked, report a wrong program or unfinished update to the caller.
    let result = serve(args)?;
    if result.is_ok()
        && command == "proof-run"
        && let [verb, root, _, status, ..] = args
        && verb == "end"
        && status != "0"
        && let Err(e) = proofs::judge::of(&path(root), option_env!("SMFF_SOURCE").unwrap_or_default())
    {
        return Some(failure(e));
    }
    Some(result.unwrap_or_else(failure))
}

fn failure(error: Trouble) -> u8 {
    if matches!(error, Trouble::Stopped(_)) {
        return checks::exit_code(Err(error));
    }
    // A project path alone can fill Trouble::why's 200 characters. Keep
    // the complete digest and the order to recover, even in a deep checkout.
    let why = match error {
        Trouble::Refused(message) => message,
        _ => base::text::visible(error.said(), false),
    };
    let _ = writeln!(io::stderr(), "{why}");
    2
}
