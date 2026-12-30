//! What the panel asks about the orders and the creation of a project, of processes apart that have a limit.
//!
//! No program of theirs is one of a project. What that needs is here too, and the panel uses it: which folders are left out of `PATH`,
//! the disks that may not answer, why something could not be read, and the values of an answer.
pub use base::{error, json, text};

pub mod bridge;
pub mod checkout;
pub mod creation;
pub mod files;
pub mod follower;
pub mod order_guard;
pub mod orders;
pub mod output;
pub mod process;
pub mod record;
pub mod records;
mod rows;
pub mod secret;
pub mod sync;
pub mod trouble;
pub mod values;
