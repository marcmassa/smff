//! Folders sharing a log give its reports to the first project in the list.
use crate::documents::Report;
use std::collections::{HashMap, hash_map::Entry};

#[derive(Default)]
pub(super) struct Reports {
    by_id: HashMap<String, Report>,
    questions: HashMap<String, Vec<String>>,
}

impl Reports {
    pub fn keep(&mut self, root: &str, reports: &mut Vec<Report>) {
        reports.retain(|report| {
            let Entry::Vacant(slot) = self.by_id.entry(report.id.clone()) else { return false };
            if report.asks() {
                self.questions.entry(root.to_owned()).or_default().push(report.id.clone());
            }
            slot.insert(report.clone());
            true
        });
    }

    pub fn listed(&self, root: &str) -> Vec<String> {
        self.questions.get(root).cloned().unwrap_or_default()
    }

    pub fn get(&self, number: &str) -> Option<Report> {
        self.by_id.get(number).cloned()
    }
}
