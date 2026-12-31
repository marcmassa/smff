//! What a CLI asks, and what it is answered: by the permission, or by the person who saw it whole.
//!
//! All of it is in the memory of who follows the talk, and an answer comes only by its pipe, with the digest of what was shown.
use std::collections::{HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::text::{path, unseen, visible};
use held::copies::resolved;
use held::place::random;
use held::record::{dict, named, of, or_null, word};
use kernel::look;

use crate::lines::whole;
use crate::may::{May, Verdict, may};
use crate::may_checks::Checks;
use crate::may_codex::shell;
use crate::may_words::{danger, known};

/// Bytes of a file whose difference is shown.
const LARGEST: u64 = 2_000_000;
/// What a command can be given and still be known: with more it is asked each time.
const PLAIN: [&str; 4] = ["command", "description", "timeout", "shell"];

/// A request of a CLI, which waits for its answer.
#[derive(Clone, Debug, PartialEq)]
pub struct Asked {
    /// The name that the CLI gave to it.
    pub id: String,
    /// The tool that it wants to use; None for a request that is not known.
    pub tool: Option<String>,
    /// The name of that use, by which its result is known.
    pub using: Option<String>,
    pub input: Value,
}

#[derive(Debug, PartialEq)]
pub enum Answer {
    /// With what the tool is given.
    Yes(Value),
    /// With the reason, which the agent reads.
    No(String),
    /// As a no, when the turn ends: the agent works no more.
    Ends(String),
}

/// What the person says to a question.
#[derive(Debug, PartialEq)]
pub struct Said {
    pub digest: String,
    pub yes: bool,
    pub text: String,
    /// To each question with options, by its text.
    pub answers: Value,
    /// Also for this same command, for the rest of the talk.
    pub talk: bool,
}

/// What is done with a request.
#[derive(Debug, PartialEq)]
pub enum Now {
    Answer(Asked, Answer),
    /// It waits for the person.
    Waits,
}

struct Waiting {
    number: u64,
    asked: Asked,
    view: Value,
    digest: String,
    /// Since when it is shown.
    since: Option<Instant>,
}

#[derive(Default)]
pub struct Asks {
    talk: String,
    root: PathBuf,
    may: May,
    checks: Checks,
    waiting: VecDeque<Waiting>,
    /// The commands that the person allowed for the rest of the talk.
    allowed: HashSet<String>,
    /// The uses that were asked, and those that got a yes.
    came: HashSet<String>,
    yes: HashSet<String>,
    number: u64,
}

/// Every text of a value with what cannot be seen made visible, and how much there was.
fn seen(said: &Value, hidden: &mut i64) -> Value {
    match said {
        Value::Text(said) => {
            *hidden += unseen(said) as i64;
            word(visible(said, true))
        }
        Value::List(all) => Value::List(all.iter().map(|one| seen(one, hidden)).collect()),
        Value::Dict(all) => Value::Dict(all.iter().map(|(name, one)| (visible(name, false), seen(one, hidden))).collect()),
        said => said.clone(),
    }
}

/// The lines that go and those that come, without those that both have at the beginning and at the end.
fn difference(before: &str, after: &str) -> Value {
    let [before, after] = [before, after].map(|text| text.split_inclusive('\n').collect::<Vec<_>>());
    let from = before.iter().zip(&after).take_while(|(one, other)| one == other).count();
    let ends = before[from..].iter().rev().zip(after[from..].iter().rev()).take_while(|(one, other)| one == other).count();
    let part = |all: &[&str]| word(all[from..all.len() - ends].concat());
    dict([("line", Value::Int(from as i64 + 1)), ("gone", part(&before)), ("new", part(&after))])
}

/// What a tool changes in its file; null when it is in what the tool was given.
fn change(tool: &str, input: &Value, place: &Path) -> Found<Value> {
    let text = |name| crate::text(input, name);
    Ok(match tool {
        "Edit" => dict([("gone", word(text("old_string"))), ("new", word(text("new_string")))]),
        "Write" => match look::read(place, LARGEST)?.map(String::from_utf8) {
            None => difference("", text("content")),
            Some(Ok(before)) => difference(&before, text("content")),
            Some(Err(_)) => return wrong("what it has now is not a text"),
        },
        "Patch" => dict([("files", of(input, "changes").clone())]),
        _ => Value::Null,
    })
}

/// The questions with options that a person can answer: each one with its text, which is no other's.
fn options(input: &Value) -> Option<Vec<&str>> {
    let all: Vec<&str> = of(input, "questions").list()?.iter().map(|one| of(one, "question").text()).collect::<Option<_>>()?;
    let one: HashSet<&&str> = all.iter().collect();
    (!all.is_empty() && one.len() == all.len()).then_some(all)
}

/// What the tool of a question with options is given: the same, and the answers.
fn answered(input: &Value, answers: &Value) -> Found<Value> {
    let (Some(asked), Some(said), Some(given)) = (options(input), answers.dict(), input.dict()) else {
        return wrong("the answers are not understood");
    };
    let good = |name: &&str| of(answers, name).text().is_some_and(|said| !said.trim().is_empty());
    if said.len() != asked.len() || !asked.iter().all(good) {
        return wrong("each question needs its answer");
    }
    let more = given.iter().filter(|(name, _)| name != "answers").cloned();
    Ok(Value::Dict(more.chain([("answers".into(), answers.clone())]).collect()))
}

impl Asks {
    pub fn new(talk: &str, root: &Path, may: May, checks: Checks) -> Self {
        Self { talk: talk.into(), root: root.into(), may, checks, ..Self::default() }
    }

    /// What the checks were when the talk began; None when it may not run them.
    pub fn checks(&self) -> Option<String> {
        (self.may == May::Checks).then(|| self.checks.digest())
    }

    /// The question that the person sees now; null without one.
    pub fn shown(&self) -> Value {
        self.waiting.front().map_or(Value::Null, |one| {
            let mut view = one.view.clone();
            if let Value::Dict(fields) = &mut view {
                fields.push(("digest".into(), word(&one.digest)));
            }
            view
        })
    }

    /// The view of the one that was asked last, to keep it.
    pub fn newest(&self) -> Value {
        self.waiting.iter().max_by_key(|one| one.number).map_or(Value::Null, |one| one.view.clone())
    }

    /// All that is shown of a request. An error when it cannot be shown whole.
    fn view(&self, asked: &Asked, why: &str, changed: Vec<Value>) -> Found<Value> {
        let (tool, input) = (asked.tool.as_deref().unwrap_or_default(), &asked.input);
        let (mut hidden, text) = (0, |name| of(input, name).text());
        let leads = text("file_path").or(text("notebook_path")).map(|said| resolved(&self.root.join(path(said))));
        let changes = leads.as_deref().or((tool == "Patch").then_some(&self.root)).map(|place| change(tool, input, place));
        let (changes, unknown) = match changes {
            Some(Err(error)) => (Value::Null, Some(format!("the difference cannot be shown: {error}"))),
            changes => (changes.and_then(Result::ok).unwrap_or(Value::Null), None),
        };
        let command = text("command").filter(|_| shell(tool));
        let view = dict([
            ("tool", word(visible(tool, false))),
            ("id", word(&asked.id)),
            ("why", word(why)),
            ("folder", seen(&named(&self.root), &mut hidden)),
            ("command", command.map_or(Value::Null, |said| seen(&word(said), &mut 0))),
            ("file", leads.as_deref().map_or(Value::Null, |place| seen(&named(place), &mut 0))),
            ("change", seen(&changes, &mut 0)),
            ("unknown", or_null(unknown)),
            ("input", seen(input, &mut hidden)),
            ("hidden", Value::Int(hidden)),
            ("danger", Value::List(danger(command.unwrap_or_default()).into_iter().map(word).collect())),
            ("changed", seen(&Value::List(changed), &mut hidden)),
            ("talk", Value::Bool(command.is_some_and(|said| self.plain(asked) && known(said, &self.root)))),
        ]);
        if whole(&view) { Ok(view) } else { wrong("it is too long to be shown whole, so it is refused. Do it in smaller parts") }
    }

    fn plain(&self, asked: &Asked) -> bool {
        asked.input.dict().is_some_and(|all| all.iter().all(|(name, _)| PLAIN.contains(&name.as_str())))
    }

    /// What the permission says now, and what the person would see.
    fn judged(&self, asked: &Asked) -> Result<Option<Value>, String> {
        let Some(tool) = &asked.tool else { return Err("SMFF does not know this request, so it is refused".into()) };
        if asked.id.is_empty() || asked.using.is_none() {
            return Err("SMFF does not know which use of a tool this is, so it is refused".into());
        }
        let why = match may(self.may, &self.root, tool, &asked.input) {
            Verdict::Pass => return Ok(None),
            Verdict::No(why) => return Err(why),
            Verdict::Ask(why) => why,
        };
        if tool == "AskUserQuestion" && options(&asked.input).is_none() {
            return Err("SMFF does not understand these questions. Ask them in your text".into());
        }
        let mut changed = Vec::new();
        if shell(tool)
            && self.plain(asked)
            && let Some(command) = of(&asked.input, "command").text()
        {
            if self.allowed.contains(command) && known(command, &self.root) {
                return Ok(None);
            }
            match self.checks.changed(&self.root, command) {
                Some(since) if since.is_empty() => return Ok(None),
                since => changed = since.unwrap_or_default(),
            }
        }
        let why = if changed.is_empty() { why } else { "this check changed since the talk began".into() };
        self.view(asked, &why, changed).map(Some).map_err(|error| error.to_string())
    }

    fn yes(&mut self, asked: Asked, input: Value) -> Now {
        self.yes.extend(asked.using.clone());
        Now::Answer(asked, Answer::Yes(input))
    }

    pub fn ask(&mut self, asked: Asked) -> Now {
        self.came.extend(asked.using.clone());
        match self.judged(&asked) {
            Ok(None) => {
                let input = asked.input.clone();
                self.yes(asked, input)
            }
            Ok(Some(view)) => self.wait(asked, view, false),
            Err(why) => Now::Answer(asked, Answer::No(why)),
        }
    }

    fn wait(&mut self, asked: Asked, view: Value, first: bool) -> Now {
        let Ok(chance) = random::<16>() else {
            return Now::Answer(asked, Answer::No("SMFF could not ask, so it is refused".into()));
        };
        self.number += 1;
        let number = Value::Int(self.number.cast_signed());
        let chance = Value::List(chance.iter().map(|byte| Value::Int((*byte).into())).collect());
        // What it was given goes as it came: two texts can be shown alike.
        let all = Value::List(vec![word(&self.talk), number, chance, view.clone(), asked.input.clone()]);
        let one = Waiting { number: self.number, asked, view, digest: sha256(all.to_json().as_bytes()), since: None };
        self.waiting.insert(if first { 0 } else { self.waiting.len() }, one);
        self.show();
        Now::Waits
    }

    fn show(&mut self) {
        if let Some(one) = self.waiting.front_mut() {
            one.since.get_or_insert_with(Instant::now);
        }
    }

    fn take(&mut self) -> Option<Asked> {
        let one = self.waiting.pop_front();
        self.show();
        one.map(|one| one.asked)
    }

    /// The answer of the person. An error leaves the question as it is.
    pub fn answer(&mut self, said: Said) -> Found<Now> {
        let Some(one) = self.waiting.front().filter(|one| one.digest == said.digest) else {
            return wrong("that question is over, or it is another one: nothing was answered");
        };
        if said.yes && said.talk && !of(&one.view, "talk").is_true() {
            return wrong("this can be allowed only once");
        }
        let input = if said.yes && one.asked.tool.as_deref() == Some("AskUserQuestion") {
            answered(&one.asked.input, &said.answers)?
        } else {
            one.asked.input.clone()
        };
        let why = if said.text.trim().is_empty() { "without a reason" } else { &said.text };
        let now = if said.yes { self.judged(&one.asked) } else { Err(format!("The person said no: {why}")) };
        let view = one.view.clone();
        let Some(asked) = self.take() else { return wrong("nothing is asked") };
        match now {
            Err(why) => Ok(Now::Answer(asked, Answer::No(why))),
            // A link, a file or a check is another since it was shown: that is what the person has to see.
            Ok(Some(now)) if now != view => Ok(self.wait(asked, now, true)),
            Ok(_) => {
                if said.talk {
                    self.allowed.extend(of(&input, "command").text().map(Into::into));
                }
                Ok(self.yes(asked, input))
            }
        }
    }

    /// One that nobody answered in time.
    pub fn late(&mut self, limit: Duration) -> Option<Asked> {
        let late = self.waiting.front()?.since.is_some_and(|since| since.elapsed() >= limit);
        late.then(|| self.take())?
    }

    /// The CLI does not ask it any more; without a name, none.
    pub fn over(&mut self, id: Option<&str>) -> Vec<Asked> {
        let (gone, stay) = std::mem::take(&mut self.waiting).into_iter().partition(|one| id.is_none_or(|id| one.asked.id == id));
        self.waiting = stay;
        self.show();
        let gone: VecDeque<Waiting> = gone;
        gone.into_iter().map(|one| one.asked).collect()
    }

    /// What the permission says of a use of a tool.
    pub fn verdict(&self, tool: &str, input: &Value) -> Verdict {
        may(self.may, &self.root, tool, input)
    }

    /// Whether the CLI asked for a use, whatever it was answered.
    pub fn came(&self, using: &str) -> bool {
        self.came.contains(using)
    }

    /// Whether a use of a tool that asks ended well and nobody said yes to it here: then what asks does not work.
    pub fn unasked(&self, tool: &str, using: &str) -> bool {
        !matches!(tool, "Read" | "Grep" | "Glob" | "Agent" | "Task" | "AskUserQuestion") && !self.yes.contains(using)
    }
}

#[cfg(test)]
#[path = "../tests/unit/ask.rs"]
mod tests;
