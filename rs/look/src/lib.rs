//! The files and the lists of a project that `orders`, `create` and `panel` read.
//!
//! **Empty:** its Rust is still in `panel-rs/`, which is not finished, and Python serves it. A later part of the migration joins them.

/// The exit code of a command of this crate; None for any other.
pub fn serve(_command: &str, _args: &[String]) -> Option<u8> {
    None
}
