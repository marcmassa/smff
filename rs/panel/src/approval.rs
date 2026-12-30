//! Verify the stored approval against the selected spec's original bytes.
pub(crate) use kernel::approval::{spec_digest, task_structure_digest as task_digest};

use crate::files::{TEXT, join, read_bytes};
use crate::json::{Json, Object};
use crate::refs::Id;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Approval {
    pub by: Option<String>,
    pub reference: Option<String>,
    pub commit: Option<Id>,
    pub at: Option<i64>,
    pub stale: bool,
}

impl Json for Approval {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("by", &self.by).put("reference", &self.reference).put("commit", &self.commit).put("at", &self.at);
        if self.stale {
            object.put("stale", &true);
        }
        object.end();
    }
}

impl Approval {
    pub(crate) fn check(&mut self, spec: &str, folders: &[String], digest: Option<&str>, tasks: Option<&str>) {
        let read = |name| read_bytes(&join(spec, name), TEXT, folders).ok();
        let valid = || {
            self.by.as_ref()?;
            let spec = spec_digest(&read("requirements.md")?, &read("design.md")?);
            Some(digest? == spec && tasks? == task_digest(&read("tasks.md")?))
        };
        self.stale = valid() != Some(true);
    }
}
