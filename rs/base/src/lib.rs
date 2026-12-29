//! Shared command support from panel-rs at 96d80e79aa23a13456463e113dcbd2ceb51a7e31.

pub mod chars;
pub mod digest;
pub mod error;
pub mod files;
pub mod git;
pub mod json;
pub mod order_guard;
pub mod process;
pub mod text;

/// Only a build from a source snapshot has a digest to report.
pub const SOURCE_DIGEST: Option<&str> = option_env!("SMFF_SOURCE");
