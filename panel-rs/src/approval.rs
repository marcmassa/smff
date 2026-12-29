//! Verify the stored approval against the selected spec's original bytes.
use crate::digest::sha256;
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

#[cfg(feature = "probe")]
impl crate::probe::FromJson for Approval {
    fn from_json(value: &crate::json::Value) -> Result<Self, String> {
        use crate::probe::field;
        Ok(Self {
            by: field(value, "by")?,
            reference: field(value, "reference")?,
            commit: field(value, "commit")?,
            at: field(value, "at")?,
            stale: field::<Option<bool>>(value, "stale")?.unwrap_or(false),
        })
    }
}

pub(crate) fn spec_digest(requirements: &[u8], design: &[u8]) -> String {
    let mut bytes = b"harness-sdd-spec-v1\0".to_vec();
    for file in [requirements, design] {
        bytes.extend_from_slice(&(file.len() as u64).to_be_bytes());
        bytes.extend_from_slice(file);
    }
    sha256(&bytes)
}

// approval.CHECKBOX_MARKER works on bytes. Blank zero or one byte inside
// the leading box only, excluding Markdown link labels.
fn checkbox(line: &[u8]) -> Option<(usize, usize)> {
    let mut pos = 0;
    let indent = |b: &&u8| matches!(b, b' ' | b'\t');
    pos += line.iter().take_while(indent).count();
    match line.get(pos)? {
        b'-' | b'*' | b'+' => pos += 1,
        b'0'..=b'9' => {
            pos += line[pos..].iter().take_while(|c| c.is_ascii_digit()).count();
            if !matches!(line.get(pos), Some(b'.' | b')')) {
                return None;
            }
            pos += 1;
        }
        _ => {}
    }
    pos += line[pos..].iter().take_while(indent).count();
    if line.get(pos) != Some(&b'[') {
        return None;
    }
    let start = pos + 1;
    let end = [start + 1, start].into_iter().find(|&at| line.get(at) == Some(&b']') && line.get(at + 1) != Some(&b'('))?;
    Some((start, end))
}

pub(crate) fn task_digest(tasks: &[u8]) -> String {
    let mut bytes = b"harness-sdd-tasks-v1\0".to_vec();
    for line in tasks.split_inclusive(|&b| b == b'\n') {
        if let Some((start, end)) = checkbox(line) {
            bytes.extend_from_slice(&line[..start]);
            bytes.push(b' ');
            bytes.extend_from_slice(&line[end..]);
        } else {
            bytes.extend_from_slice(line);
        }
    }
    sha256(&bytes)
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

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_leading_checkbox_is_progress() {
        for line in ["[]", "  [x]", "+[!]", "\t42) [?]", "7. [x]", "* [ ]"] {
            assert!(checkbox(line.as_bytes()).is_some(), "{line}");
        }
        for line in ["x [x]", "[x](target)", "12 [ ]", "[é]", "[-x]", "- 1. [ ]"] {
            assert!(checkbox(line.as_bytes()).is_none(), "{line}");
        }
        assert_ne!(spec_digest(b"a", b"bc"), spec_digest(b"ab", b"c"));
    }
}
