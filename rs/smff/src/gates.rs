//! What the gates need of each other.
use std::env;
use std::io::{self, Write};
use std::path::Path;

use base::error::{Found, Trouble};
use base::json::Value;
use base::text::{from_os, path};
use flow::Listener;
use orders::new::Counted;
use orders::record::Record;

/// Who hears what the states, the checks and the merges tell.
pub fn listeners() -> Vec<&'static dyn Listener> {
    let orders: &[&dyn Listener] = &[&orders::left::Approvals];
    [insight::LISTENERS, orders].concat()
}

pub fn services<'a>(listeners: &'a [&'a dyn Listener]) -> flow::Services<'a> {
    flow::Services { listeners }
}

/// What `order` needs of the briefs and of the reports. Neither crate can know the orders.
pub struct Pieces;

impl orders::new::Pieces for Pieces {
    fn brief(&self, root: &Path) -> Found<String> {
        briefs::brief(&from_os(root.as_os_str()), crate::SOURCE_DIGEST)
    }

    fn spec(&self, root: &Path, feature: &Value, features: &[Value]) -> Found<Counted> {
        let found = briefs::facts(&from_os(root.as_os_str()), feature, features)?;
        let folder = root.join(path(&found.folder));
        Ok(Counted { folder, requirements: found.requirements, tasks: found.tasks, gaps: found.gaps })
    }

    fn keep(&self, root: &Path, answer: &str, record: &Record) -> Found<Option<String>> {
        if !kernel::optional::installed(root, "insight")? {
            return Ok(None);
        }
        let of = |name| record.get(name).text();
        let [cli, order] = ["cli", "id"].map(|name| of(name).unwrap_or_default());
        insight::keep_order_report(root, answer.as_bytes(), cli, of("feature"), order).map(Some)
    }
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
    if command == "on-edit" && crate::cut::replies(args) {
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
