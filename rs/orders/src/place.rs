//! Where the orders of a repository are, and their records: `smff/orders/<id>/`.
pub use held::place::*;
#[cfg(test)]
use {crate::record::Record, std::path::Path};

#[cfg(test)]
#[path = "../tests/unit/place.rs"]
pub(crate) mod tests;
