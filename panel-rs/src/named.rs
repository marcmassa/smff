//! The key of the feature that a text of the log names: by its key, its identifier, its name, or both.
use std::collections::{HashMap, HashSet};

use crate::raw::Feature;

pub struct Named<'a> {
    keys: HashSet<&'a str>,
    found: HashMap<String, HashSet<&'a str>>,
}

impl<'a> Named<'a> {
    pub fn new(features: &'a [Feature]) -> Self {
        let mut found: HashMap<String, HashSet<&str>> = HashMap::new();
        for item in features {
            let (id, name) = (item.id.as_deref(), item.name.as_deref());
            let both = format!("{}-{}", id.unwrap_or("None"), name.unwrap_or("None"));
            for name in [id, name, Some(&both)].into_iter().flatten() {
                found.entry(name.into()).or_default().insert(&item.key);
            }
        }
        Named { keys: features.iter().map(|item| &*item.key).collect(), found }
    }

    /// None for a name that two features share; the name itself when no feature that was read has it.
    pub fn key<'b>(&self, name: Option<&'b str>) -> Option<&'b str>
    where
        'a: 'b,
    {
        let name = name?;
        match self.found.get(name) {
            Some(keys) if !self.keys.contains(name) => keys.iter().next().copied().filter(|_| keys.len() == 1),
            _ => Some(name),
        }
    }
}
