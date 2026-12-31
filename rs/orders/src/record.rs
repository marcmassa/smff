//! The record of an order, `order.json`.
pub use held::record::*;
#[cfg(test)]
use {base::json::Value, kernel::git_state};

#[cfg(test)]
#[path = "../tests/unit/record.rs"]
mod tests;
