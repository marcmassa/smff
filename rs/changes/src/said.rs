//! The lines of the remarks: how one is written, and which ones are read.
use std::collections::{BTreeMap, BTreeSet};

use base::json::{Object, Value, parse_bytes};
use base::text::cut;
use kernel::git_state::is_object_id;

/// Of what somebody says, and of all that is said of one change.
pub const TEXT: u64 = 20_000;
pub const LARGEST: u64 = 8 << 20;
pub const QUOTE: usize = 2000;
pub const PATH: usize = 4096;

#[derive(PartialEq)]
pub struct Remark {
    pub id: String,
    pub at: String,
    pub by: String,
    pub order: Option<String>,
    pub commit: String,
    pub saved: bool,
    /// The file, its line then, and what that line said.
    pub line: Option<(String, u64, String)>,
    pub text: String,
}

pub type Solved = (String, String, String);

/// What some files say, each thing as the first one that says it. A name is of one remark: another with the same name, which would
/// be solved with it, is of those that are not read.
#[derive(Default)]
pub struct All {
    pub remarks: Vec<(Remark, bool)>,
    pub names: BTreeMap<String, usize>,
    pub solved: BTreeMap<String, (Solved, bool)>,
    pub broken: BTreeSet<Vec<u8>>,
}

impl All {
    /// `inside`: only the change itself has it.
    pub fn add(&mut self, said: &[u8], inside: bool) {
        for line in said.split(|&byte| byte == b'\n').filter(|line| !line.is_empty()) {
            match Said::read(line) {
                Some(Said::Solved(one)) => _ = self.solved.entry(one.0.clone()).or_insert((one, inside)),
                Some(Said::Remark(one)) if !self.names.contains_key(&one.id) => {
                    self.names.insert(one.id.clone(), self.remarks.len());
                    self.remarks.push((one, inside));
                }
                Some(Said::Remark(one)) if self.remarks[self.names[&one.id]].0 == one => (),
                _ => _ = self.broken.insert(line.to_vec()),
            }
        }
    }

    pub fn is_open(&self, remark: &Remark) -> bool {
        self.solved.get(&remark.id).is_none_or(|(_, inside)| *inside)
    }
}

enum Said {
    Remark(Remark),
    Solved(Solved),
}

impl Said {
    /// None for one that is not whole: a text that is of another kind would be shown as what it is not.
    fn read(line: &[u8]) -> Option<Self> {
        let said = parse_bytes(line)?;
        let text = |name: &str| said.get(name).and_then(Value::text).map(String::from);
        let is_id = |id: &String| id.len() == 8 && id.bytes().all(|one| one.is_ascii_hexdigit());
        let (id, at, by) = (text("id").filter(is_id)?, text("at")?, text("by")?);
        match said.get("kind")?.text()? {
            "solved" => Some(Self::Solved((text("of").filter(is_id)?, by, at))),
            "remark" => {
                let line = match (said.get("path")?, said.get("line")?, said.get("quote")?) {
                    (Value::Null, Value::Null, Value::Null) => None,
                    (Value::Text(file), Value::Int(line), Value::Text(quote)) => {
                        Some((file.clone(), u64::try_from(*line).ok()?, quote.clone()))
                    }
                    _ => return None,
                };
                let Value::Bool(saved) = *said.get("saved")? else { return None };
                let order = match said.get("order")? {
                    Value::Null => None,
                    order => Some(order.text()?.into()),
                };
                let commit = text("commit").filter(|commit| is_object_id(commit))?;
                let text = text("text")?;
                // Nobody writes a longer one with this program.
                let fits = |(file, _, quote): &(String, u64, String)| file.len() <= PATH && cut(quote, QUOTE) == quote;
                (text.len() as u64 <= TEXT && line.as_ref().is_none_or(fits)).then_some(Self::Remark(Remark {
                    id,
                    at,
                    by,
                    order,
                    commit,
                    saved,
                    line,
                    text,
                }))
            }
            _ => None,
        }
    }
}

impl Remark {
    pub fn written(&self) -> String {
        let mut line = String::new();
        let mut said = Object::new(&mut line);
        let or = |text: Option<&String>| text.map_or(Value::Null, |text| Value::Text(text.clone()));
        said.put("id", &self.id).put("at", &self.at).put("kind", "remark").put("by", &self.by);
        said.put("order", &or(self.order.as_ref())).put("commit", &self.commit).put("saved", &self.saved);
        said.put("path", &or(self.line.as_ref().map(|line| &line.0)));
        said.put("line", &self.line.as_ref().map_or(Value::Null, |line| Value::Int(line.1 as i64)));
        said.put("quote", &or(self.line.as_ref().map(|line| &line.2))).put("text", &self.text);
        said.end();
        line
    }
}
