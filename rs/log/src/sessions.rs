use base::error::{Found, Trouble};
use base::json::Value;
use std::collections::{BTreeMap, HashSet};

pub type Key = (String, String);

#[derive(Default)]
pub struct Session {
    pub at: String,
    pub names: HashSet<String>,
    pub pid: Option<u32>,
    pub repeated: bool,
}

pub fn word<'a>(row: &'a Value, name: &str) -> Found<&'a str> {
    row.get(name).and_then(Value::text).filter(|v| !v.is_empty()).ok_or_else(|| Trouble::Other("unknown".into()))
}

pub fn key(row: &Value) -> Found<Key> {
    let cli = if row.get("agent").is_some() { word(row, "agent")? } else { "" };
    Ok((word(row, "session")?.into(), cli.into()))
}

pub fn open(rows: Vec<Value>) -> Found<BTreeMap<Key, Session>> {
    let mut live = BTreeMap::<Key, Session>::new();
    let mut starts = HashSet::new();
    for row in rows {
        match word(&row, "event")? {
            "session finished" => {
                live.remove(&key(&row)?);
            }
            event @ ("session started" | "turn started" | "agent started") => {
                let id = key(&row)?;
                let session = live.entry(id.clone()).or_default();
                if event == "session started" {
                    session.at = word(&row, "at")?.into();
                    session.repeated = !starts.insert((id, session.at.clone()));
                }
                session.names.insert(word(&row, "worktree")?.into());
            }
            _ => (),
        }
    }
    Ok(live)
}
