//! What could not be read of a folder: it is said, and hides nothing else.
use base::error::{Found, Trouble};
use base::text::clean_to;

#[derive(Default)]
pub(crate) struct Notes(Vec<String>);

impl Notes {
    pub fn add(&mut self, place: &str, why: &str) {
        self.0.push(format!("{}: {why}", clean_to(place, 500)));
    }

    /// What was found. None for what is not there, which is no problem, and for what cannot be read, which is one.
    pub fn attempt<T>(&mut self, place: &str, found: Found<T>) -> Option<T> {
        match found {
            Ok(found) => Some(found),
            Err(Trouble::Missing(_)) => None,
            Err(error) => {
                self.add(place, &error.why());
                None
            }
        }
    }

    /// What was found, `absent` when it is not there, or None when it cannot be known.
    pub fn sure<T>(&mut self, place: &str, found: Found<T>, absent: T) -> Option<T> {
        self.attempt(place, if matches!(found, Err(Trouble::Missing(_))) { Ok(absent) } else { found })
    }

    pub fn count(&self) -> usize {
        self.0.len()
    }

    pub fn why(&self) -> Option<String> {
        (!self.0.is_empty()).then(|| self.0.join("; "))
    }
}
