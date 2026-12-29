//! Errors for bounded file reads and child processes.
use std::fmt;
use std::io;

use crate::text::{clean, squeezed};

#[derive(Clone, Debug, PartialEq)]
pub enum Trouble {
    /// It is not there.
    Missing(String),
    /// The same may be readable in a moment.
    Late(String),
    /// An already escaped reason containing the evidence for a refusal.
    Refused(String),
    Other(String),
}

pub type Found<T> = Result<T, Trouble>;

/// An error that says this.
pub fn wrong<T>(why: impl Into<String>) -> Found<T> {
    Err(Trouble::Other(why.into()))
}

impl Trouble {
    pub fn said(&self) -> &str {
        match self {
            Trouble::Missing(said) | Trouble::Late(said) | Trouble::Refused(said) | Trouble::Other(said) => said,
        }
    }

    /// The reason, as it can be shown.
    pub fn why(&self) -> String {
        if let Self::Refused(why) = self {
            return why.clone();
        }
        clean(&squeezed(self.said()))
    }
}

impl fmt::Display for Trouble {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str(self.said())
    }
}

/// The words of the system for an error, without its number.
pub fn words(error: &io::Error) -> String {
    let said = error.to_string();
    said.split(" (os error ").next().unwrap_or_default().to_string()
}

impl From<io::Error> for Trouble {
    fn from(error: io::Error) -> Self {
        let said = words(&error);
        if error.kind() == io::ErrorKind::NotFound { Trouble::Missing(said) } else { Trouble::Other(said) }
    }
}
