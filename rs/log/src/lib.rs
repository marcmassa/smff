//! The activity log: `on-agent` and `emit`.
mod activity;
mod agent_events;
mod turn;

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
