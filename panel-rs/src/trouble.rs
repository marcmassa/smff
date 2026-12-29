//! What could not be read, and why, in one line. One project, or one file of it, never hides the rest.
pub use crate::error::{Found, Trouble, words, wrong};
use crate::record::record;
use crate::text::clean_to;

record! {
    Problem { code: String, r#where: String, why: String }
}

/// What could not be read of a project, and whether it is worth to read it again without a change.
#[derive(Debug, Default)]
pub struct Notes {
    pub problems: Vec<Problem>,
    pub retry: bool,
}

impl Notes {
    pub fn add(&mut self, code: &str, place: &str, why: impl Into<String>) {
        self.problems.push(Problem { code: code.into(), r#where: clean_to(place, 500), why: why.into() });
    }

    /// What was found. What is not there is None and no problem; what cannot be read is one.
    pub fn attempt<T>(&mut self, code: &str, place: &str, found: Found<T>) -> Option<T> {
        match found {
            Ok(found) => Some(found),
            Err(Trouble::Missing(_)) => None,
            Err(trouble) => {
                self.retry |= matches!(trouble, Trouble::Late(_));
                self.add(code, place, trouble.why());
                None
            }
        }
    }

    /// Takes the notes of a part that was read apart.
    pub fn join(&mut self, other: Notes) {
        self.problems.extend(other.problems);
        self.retry |= other.retry;
    }
}
