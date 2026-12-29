//! Re-seal the current fleet plan with its render record. Only the record
//! may be reused, never the actions or the digest of a previous read.
use crate::digest::sha256;
use crate::files::{join, mark_of, plain_path};
use crate::json::{Json, Value};
use crate::refs::Id;
use crate::text::path;
use crate::values::dict;
use std::time::{Duration, SystemTime};

#[derive(Clone, PartialEq)]
pub(super) struct State {
    pub revision: u64,
    pub commit: Id,
    pub stamp: u64,
    pub generated: String,
}

struct Render {
    at: SystemTime,
    state: State,
    digest: String,
    record: Value,
}

#[derive(Default)]
pub(in crate::answers::updates) struct Cache {
    last: Option<State>,
    render: Option<Render>,
}

/// Fleet checks indicators of a previous render outside the inventory.
/// Verify those paths after the helper exits, including absent places
/// where a new CLI might have appeared during the read.
pub(super) fn generated(root: &str, marks: &Value) -> Option<String> {
    for pair in marks.list()? {
        let [name, before] = pair.list()? else { return None };
        let name = name.text()?;
        if !plain_path(name) {
            return None;
        }
        let current = match path(&join(root, name)).symlink_metadata() {
            Ok(meta) => Value::from(mark_of(&meta).to_vec()),
            Err(e) if matches!(e.kind(), std::io::ErrorKind::NotFound | std::io::ErrorKind::NotADirectory) => Value::Null,
            Err(_) => return None,
        };
        if *before != current {
            return None;
        }
    }
    Some(sha256(marks.to_json().as_bytes()))
}

fn sort(value: &mut Value) {
    match value {
        Value::Dict(items) => {
            items.sort_by(|a, b| a.0.cmp(&b.0));
            for (_, v) in items {
                sort(v)
            }
        }
        Value::List(items) => items.iter_mut().for_each(sort),
        _ => (),
    }
}

fn seal(body: &Value, render: &Value) -> Option<String> {
    let mut fields = body.dict()?.to_vec();
    fields.retain(|(k, _)| k != "plan_digest");
    fields.push(("render".into(), render.clone()));
    let mut plan = Value::Dict(fields);
    sort(&mut plan);
    Some(sha256(plan.to_json().as_bytes()))
}

impl Cache {
    pub(super) fn remember(&mut self, answer: &Value, at: SystemTime) {
        self.render = self.last.clone().and_then(|state| {
            Some(Render {
                state,
                at,
                digest: answer.get("plan_digest")?.text()?.to_string(),
                record: answer.get("render")?.clone(),
            })
        });
    }

    pub(super) fn digest(&mut self, state: State, body: &Value, clis: &Value) -> Option<(String, Vec<String>)> {
        let now = SystemTime::now();
        if self
            .render
            .as_ref()
            .is_some_and(|r| r.state != state || !now.duration_since(r.at).is_ok_and(|age| age <= Duration::from_secs(600)))
        {
            self.render = None;
        }
        self.last = Some(state);
        if clis.list()?.is_empty() {
            let empty = dict!("clis" => Value::List(vec![]), "edited" => Value::Dict(vec![]));
            return Some((seal(body, &empty)?, vec![]));
        }
        let result = self.render.as_ref()?;
        if result.record.get("clis")? != clis {
            return None;
        }
        let digest = seal(body, &result.record)?;
        if result.digest != digest {
            return None;
        }
        let mut edited = result.record.get("edited")?.dict()?.iter().map(|(key, _)| key.clone()).collect::<Vec<_>>();
        edited.sort();
        Some((digest, edited))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_matching_recent_render_counts() {
        let clis = Value::List(vec!["codex".into()]);
        let record = dict!("clis" => clis.clone(), "edited" => dict!("z" => "x", "a" => Value::Null));
        let body = dict!("to" => "1", "from" => "0");
        let state = State { revision: 0, stamp: 1, commit: "abc".into(), generated: "same".into() };
        let mut cache = Cache::default();
        for (age, valid) in [(601, false), (0, true)] {
            cache.render = Some(Render {
                at: SystemTime::now() - Duration::from_secs(age),
                state: state.clone(),
                digest: seal(&body, &record).unwrap(),
                record: record.clone(),
            });
            assert!(cache.digest(state.clone(), &body, &Value::List(vec!["other".into()])).is_none());
            assert!(cache.digest(state.clone(), &dict!("to" => "2"), &clis).is_none());
            assert_eq!(cache.digest(state.clone(), &body, &clis).map(|p| p.1), valid.then(|| vec!["a".into(), "z".into()]));
        }
        let changed = State { revision: 1, ..state.clone() };
        assert!(cache.digest(changed, &body, &clis).is_none());
        assert!(cache.digest(state, &body, &clis).is_none());
    }
}
