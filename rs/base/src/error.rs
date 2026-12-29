//! Errors for bounded file reads and child processes.
use std::{fmt, io};

use crate::text::{clean, squeezed};

#[derive(Clone, Debug, PartialEq)]
pub enum Trouble {
    Missing(String),
    /// The same may be readable in a moment.
    Late(String),
    /// Unwind before exiting with 128 + signal.
    Stopped(i32),
    /// Already escaped for display.
    Refused(String),
    Other(String),
}

pub type Found<T> = Result<T, Trouble>;

pub fn wrong<T>(why: impl Into<String>) -> Found<T> {
    Err(Trouble::Other(why.into()))
}

impl Trouble {
    pub fn said(&self) -> &str {
        match self {
            Self::Stopped(_) => "stopped by signal",
            Self::Missing(s) | Self::Late(s) | Self::Refused(s) | Self::Other(s) => s,
        }
    }

    pub fn why(&self) -> String {
        match self {
            Self::Stopped(_) | Self::Refused(_) => self.to_string(),
            _ => clean(&squeezed(self.said())),
        }
    }
}

impl fmt::Display for Trouble {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Stopped(signal) => write!(out, "stopped by signal {signal}"),
            _ => out.write_str(self.said()),
        }
    }
}

/// Omit the OS error number.
pub fn words(error: &io::Error) -> String {
    let said = error.to_string();
    said.split(" (os error ").next().unwrap_or_default().to_string()
}

impl From<io::Error> for Trouble {
    fn from(error: io::Error) -> Self {
        let said = words(&error);
        if error.kind() == io::ErrorKind::NotFound { Self::Missing(said) } else { Self::Other(said) }
    }
}
