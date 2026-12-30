//! Private reports, events, log digests and the results behind the panel's measures.

use base::error::Found;
use kernel::events::Listener;

mod digest;
mod emit;
mod report;
mod telemetry;
mod test_reports;

pub use digest::{DigestState, digest_state, refresh_digests};
pub use emit::checks_finished;
pub use report::keep_order_report;
pub use telemetry::Telemetry;
pub use test_reports::record_tests;

/// For callers of kernel::events::emit. Each listener still requires its module in the project's catalogue.
pub const LISTENERS: &[&dyn Listener] = &[&log::Activity, &Telemetry];

/// None for commands outside Insight. The dispatcher prints errors and returns 2.
pub fn serve(command: &str, args: &[String], _running: Option<&str>) -> Option<Found<u8>> {
    match command {
        "emit" => Some(emit::run(args)),
        "report" => Some(report::run(args)),
        "digest" => Some(digest::run(args)),
        "on-run-end" => Some(Ok(digest::on_run_end(args))),
        _ => None,
    }
}
