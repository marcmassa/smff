//! The panel of SMFF: a local page that shows the projects of a person and changes none of them.
pub use base::{chars, digest, error, json, text};
pub use desk::files;
use desk::{bridge, checkout, order_guard, output, process, record, secret, sync, trouble, values};
pub use past::{git, history, panel_git, patterns, refs};

pub mod agents;
pub mod answers;
pub mod arguments;
pub mod catalogue;
pub mod changes;
pub mod clock;
mod command;
pub mod documents;
pub mod events;
pub mod features;
pub mod framework;
mod given;
mod held;
mod help;
pub mod hooks;
pub mod http;
pub mod inventory;
pub mod itself;
pub mod list;
pub mod log;
pub mod measures;
pub mod model;
mod module_choices;
pub mod moments;
pub mod named;
pub mod names;
mod newer;
pub mod open;
pub mod pages;
mod project_fields;
mod project_map;
pub mod projects;
pub mod raw;
pub mod read;
mod readers;
mod seal;
pub mod server;
pub mod specs;
mod supervise;
pub mod swarm;
pub mod tar;
pub mod tasks;
pub mod tests_run;
pub mod timeline;
mod turns;
pub mod verifications;
pub mod zone;

/// The exit code of a command of this crate; None for one that it does not have. `running` is the digest of the source of this
/// program. Only the build for tests calls it.
pub fn serve(command: &str, args: &[String], running: Option<&str>) -> Option<base::error::Found<u8>> {
    match command {
        "panel" => Some(Ok(itself::serve(args, running).unwrap_or_else(|| command::run(args)))),
        _ => None,
    }
}
