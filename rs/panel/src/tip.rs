//! The latest commit on the main line and the state of its verification.
use super::Answers;
use crate::clock::moment;
use crate::files::{MANIFEST, TEXT, is_file, join, load, read_bytes, real, word};
use crate::held::held;
use crate::json::{Json, Value};
use crate::open::open_in;
use crate::panel_git::run;
use crate::record::record;
use crate::refs::{facts, main_line};
use crate::sync::locked;
use crate::text::{decoded, quoted, visible, word_of};
use crate::trouble::{Found, Trouble};
use crate::values::Said;
use crate::verifications::{FILES, place};

const VERIFY: &str = ".agents/lib/verify.py";

record! {
    ResultOf { result: String, at: Option<i64>, log: Option<String> }
}

record! {
    Tip {
        project: String,
        why: Option<&'static str>,
        said: Option<String>,
        commit: Option<String>,
        text: Option<String>,
        at: Option<i64>,
        result: Option<ResultOf>,
        state: Option<&'static str>,
        words: Option<Value>,
    }
}

fn tool(root: &str) -> Option<&'static str> {
    match crate::catalogue::of_program(root, Some("factory")) {
        None => return Some("factory"),
        Some(true) => return None,
        Some(false) => {}
    }
    let file = join(root, VERIFY);
    if !is_file(&file) {
        return Some(if is_file(&join(root, MANIFEST)) { "factory" } else { "tool" });
    }
    let has = read_bytes(&file, TEXT, &[root.to_string()]).is_ok_and(|bytes| {
        ["'--start'", "'--fresh'"].iter().all(|flag| bytes.windows(flag.len()).any(|part| part == flag.as_bytes()))
    });
    (!has).then_some("old")
}

fn kept(folder: &str, name: &str) -> Found<Value> {
    match load(&join(folder, name), &[real(folder)]) {
        Err(Trouble::Missing(_)) => Ok(Value::Null),
        other => other,
    }
}

impl Tip {
    pub(in crate::answers) fn read(root: &str, home: Option<&str>) -> Self {
        let mut tip = Self {
            project: root.into(),
            why: tool(root),
            said: None,
            commit: None,
            text: None,
            at: None,
            result: None,
            state: None,
            words: None,
        };
        if tip.why.is_none()
            && let Err(error) = tip.main(root, home)
        {
            tip.why = Some("main");
            tip.said = Some(visible(&error.why(), false));
        }
        tip
    }

    fn main(&mut self, root: &str, home: Option<&str>) -> Found<()> {
        let facts = facts(root)?;
        let branch = main_line(&facts.tips);
        let head = facts.tips.iter().find(|(name, _)| Some(name.as_str()) == branch);
        let (Some(repo), Some((_, commit))) = (facts.repository.filter(|repo| !repo.nested), head) else {
            self.why = Some("main");
            return Ok(());
        };
        let folder = place(root, Some(&repo.common));
        let bytes = run(root, &["log", "-1", "--format=%ct %s", commit])?;
        let line = decoded(&bytes);
        let (at, text) = line.split_once(' ').unwrap_or((&line, ""));
        let at = at
            .trim()
            .parse::<i64>()
            .map_err(|_| Trouble::Other(format!("invalid literal for int() with base 10: {}", quoted(at))))?;
        self.commit = Some(commit.to_string());
        self.at = Some(at);
        self.text = word_of(text, 200);
        self.words = Some(Value::Dict(vec![
            ("verify".into(), join(&folder, "drain.log").as_str().said()),
            ("verify-again".into(), join(&folder, "repeat.log").as_str().said()),
        ]));

        // A finishing worker writes the result before leaving the queue, then releases the lock.
        // Observe those three in reverse order so its result or its work is always visible.
        let mut running = open_in(root, crate::open::fleet(home))
            .into_iter()
            .filter(|one| one.what == "verification" && one.who.as_deref().is_none_or(|who| who == crate::text::cut(commit, 12)));
        let [results, queue, _] = FILES;
        let queue = kept(&folder, queue)?;
        let results = kept(&folder, results)?;
        let mut began = None;
        if let Some(record) = results.get(commit)
            && let Some(result @ ("pass" | "fail")) = record.get("result").and_then(Value::text)
        {
            let time = |key| record.get(key).and_then(Value::text).and_then(moment);
            began = time("started");
            // files::word takes the signed absolute value, which overflows at the minimum.
            let log = record.get("log").filter(|value| !matches!(value, Value::Int(i64::MIN)));
            self.result = Some(ResultOf { result: result.into(), at: time("finished"), log: word(log, 1000) });
        }
        let queued = || {
            queue.list().is_some_and(|items| items.iter().any(|entry| entry.get("commit").and_then(Value::text) == Some(commit)))
        };
        if running.any(|one| one.since.zip(began).is_none_or(|(since, start)| since > start)) {
            self.state = Some("running");
        } else if self.result.is_none() && queued() {
            self.state = Some(if held(&join(&folder, "drain.lock")) { "queued" } else { "left" });
        }
        Ok(())
    }
}

impl Answers {
    pub(super) fn tip(&self, root: Option<&str>) -> Found<Option<String>> {
        let Some(root) = root else { return Ok(None) };
        if !self.projects.roots()?.iter().any(|listed| listed == root) {
            return Ok(None);
        }
        let tip = Tip::read(root, self.home.as_deref());
        locked(&self.commits).insert(root.into(), tip.commit.clone());
        Ok(Some(tip.to_json()))
    }

    /// The commit last shown for this project, for the later confirmation check.
    pub fn listed_commit(&self, root: &str) -> Option<Option<String>> {
        locked(&self.commits).get(root).cloned()
    }
}
