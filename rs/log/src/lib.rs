//! The activity log: `on-agent` and `emit`.
use std::path::Path;
use std::sync::mpsc;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble};
use kernel::events::{Fields, Listener};

mod activity;
mod agent_events;
mod processes;
pub mod sessions;
mod titles;
mod turn;

pub use titles::read as titles;

/// Gates can emit several events. Each needs its own single-write turn, independent of the hook's deadline.
pub struct Activity;

impl Listener for Activity {
    fn place(&self) -> (&'static str, &'static str) {
        ("insight", "activity")
    }

    fn receive(&self, root: &Path, event: &str, _: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        let Some(fields) = log else { return Ok(()) };
        let (root, event, fields) = (root.to_owned(), event.to_owned(), fields.to_vec());
        let until = Instant::now() + Duration::from_secs(2);
        let (send, result) = mpsc::channel();
        turn::run(until, move |turn| {
            let writer = activity::Activity { hook: None, turn };
            let _ = send.send(writer.receive(&root, &event, None, Some(&fields)));
        });
        result
            .recv_timeout(until.saturating_duration_since(Instant::now()))
            .map_err(|_| Trouble::Late("activity writer did not finish".into()))?
    }
}

/// The exit code of a command of this crate; None for any other.
pub fn serve(command: &str, args: &[String]) -> Option<u8> {
    match command {
        "on-agent" => {
            agent_events::run(args);
            Some(0)
        }
        _ => None,
    }
}
