//! Phase 6: `events`, `git_state` and `impl_log`.
use std::cell::RefCell;
use std::fs::OpenOptions;
use std::io::Write;
use std::path::Path;

use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::text::from_os;
use kernel::events::{self, Fields, KNOWN, Kind, Listener};
use kernel::git_state::Env;
use kernel::{git_state, impl_log};

use crate::ask::{Ask, Give, bytes, dict};

pub fn answer(name: &str, ask: &Ask) -> Option<Found<Value>> {
    let (module, function) = name.split_once('.')?;
    match module {
        "events" => told(function, ask),
        "git_state" => git(function, ask),
        "impl_log" => log(function, ask),
        _ => return None,
    }
    .transpose()
}

/// The name that a kind has in `KINDS`, or the values of a list.
fn kind(kind: Kind) -> Value {
    match kind {
        Kind::One(values) => values.give(),
        other => format!("{other:?}").to_lowercase().give(),
    }
}

fn of_name(name: &str) -> Found<Kind> {
    let all =
        [Kind::Count, Kind::Seconds, Kind::Word, Kind::Name, Kind::Names, Kind::Times, Kind::Moment, Kind::Commit, Kind::Tree];
    all.into_iter().find(|one| kind(*one) == name.give()).map_or_else(|| wrong(format!("no kind {name}")), Ok)
}

/// Keeps what it is told, and then does what the question says: `well`, `error` or `panic`.
struct Recorder<'a> {
    place: (&'static str, &'static str),
    ends: String,
    heard: &'a RefCell<Vec<Value>>,
}

impl Listener for Recorder<'_> {
    fn place(&self) -> (&'static str, &'static str) {
        self.place
    }

    fn receive(&self, _root: &Path, event: &str, properties: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        let all = |fields: Option<&Fields>| fields.map_or(Value::Null, |fields| Value::Dict(fields.to_vec()));
        self.heard.borrow_mut().push(Value::List(vec![self.place.1.give(), event.give(), all(properties), all(log)]));
        match self.ends.as_str() {
            "error" => wrong("the listener fails"),
            "panic" => panic!("the listener panics"),
            _ => Ok(()),
        }
    }
}

// A test consumer of known(), sharing Python's already created file and lock.
// The clock and agent are fixed by the test. The actual activity listener belongs to rs/log.
fn write_lines(ask: &Ask) -> Found<Value> {
    let root = ask.root()?;
    let event = ask.text("event")?;
    let count = ask.number("count")?;
    let mut line = vec![
        ("v".into(), 1_i64.give()),
        ("at".into(), git_state::moment(ask.number("at")?).give()),
        ("event".into(), event.give()),
        ("feature".into(), Value::Null),
        ("agent".into(), "tester".give()),
        ("worktree".into(), from_os(root.file_name().unwrap_or_default()).give()),
    ];
    let Some(fields) = events::known(event, ask.fields("log").unwrap_or_default()) else {
        return Ok(0_i64.give());
    };
    for (name, value) in fields {
        if let Some((_, old)) = line.iter_mut().find(|(key, _)| *key == name) {
            *old = value;
        } else {
            line.push((name, value));
        }
    }
    let bytes = Value::Dict(line).to_json() + "\n";
    let mut file = OpenOptions::new().append(true).open(root.join(".harness/tests.jsonl"))?;
    if !matches!(file.try_lock(), Err(std::fs::TryLockError::WouldBlock)) {
        return wrong("the writer did not see Python's lock");
    }
    println!("locked by Python");
    std::io::stdout().flush()?;
    for _ in 0..count {
        file.lock()?;
        file.write_all(bytes.as_bytes())?;
        file.unlock()?;
    }
    Ok(count.give())
}

fn told(function: &str, ask: &Ask) -> Found<Option<Value>> {
    Ok(Some(match function {
        "KNOWN" => {
            let fields = |fields: &[(&str, Kind)]| {
                Value::Dict(fields.iter().map(|(name, value)| (name.to_string(), kind(*value))).collect())
            };
            Value::Dict(KNOWN.iter().map(|(event, all)| (event.to_string(), fields(all))).collect())
        }
        "holds" => of_name(ask.text("kind")?)?.holds(ask.value("value")?).give(),
        "write" => write_lines(ask)?,
        "known" => {
            ask.fields("log").and_then(|log| events::known(ask.maybe_text("event")?, log)).map_or(Value::Null, Value::Dict)
        }
        "emit" => {
            // `listeners` is a list of [module, path, how it ends]. The answer is what each one heard.
            let heard = RefCell::new(Vec::new());
            let all: Vec<Recorder> = ask
                .list("listeners")?
                .iter()
                .filter_map(|one| {
                    let [module, path, ends] = one.list()? else { return None };
                    let place = (&*module.text()?.to_string().leak(), &*path.text()?.to_string().leak());
                    Some(Recorder { place, ends: ends.text()?.into(), heard: &heard })
                })
                .collect();
            let all: Vec<&dyn Listener> = all.iter().map(|one| one as &dyn Listener).collect();
            events::emit(&ask.root()?, ask.text("event")?, ask.fields("properties"), ask.fields("log"), &all);
            heard.take().give()
        }
        _ => return Ok(None),
    }))
}

fn git(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let common = ask.maybe_path("common");
    Ok(Some(match function {
        "git" | "git_as" | "git_list" => {
            let (args, input) = (ask.texts("args")?, ask.maybe("input").map(|_| ask.bytes("input")).transpose()?);
            let args: Vec<&str> = args.iter().map(String::as_str).collect();
            let env = match ask.maybe_text("env") {
                None | Some("all") => Env::All,
                Some("place") => Env::Place,
                Some("keep") => Env::Keep,
                Some(_) => return wrong("unknown environment"),
            };
            let limit = ask.maybe("limit").map(|_| ask.number("limit")).transpose()?;
            let limit = limit.map(|seconds| std::time::Duration::from_secs(seconds as u64));
            let said = match function {
                "git" => git_state::git(&ask.root()?, &args, input.as_deref())?,
                "git_as" => git_state::git_as(env, &ask.root()?, &args, input.as_deref(), limit)?,
                _ => git_state::git_list(env, &ask.root()?, &args, limit)?,
            };
            dict([("code", i64::from(said.code).give()), ("out", bytes(&said.out)), ("errors", bytes(&said.errors))])
        }
        "moment" => git_state::moment(ask.number("at")?).give(),
        "is_object_id" => git_state::is_object_id(ask.text("said")?).give(),
        "require_repository" => git_state::require_repository(&ask.root()?)?.give(),
        "is_ancestor" => git_state::is_ancestor(&ask.root()?, ask.text("ancestor")?, ask.text("descendant")?)?.give(),
        "runs" => {
            let roots: Vec<_> = ask.texts("roots")?.iter().map(|root| base::text::path(root)).collect();
            git_state::runs(&roots.iter().map(|root| root.as_path()).collect::<Vec<_>>())?.give()
        }
        "common_folder" => git_state::common_folder(&ask.root()?)?.give(),
        "repository" => git_state::repository(&ask.root()?, common.as_deref())?.give(),
        "verification_place" => git_state::verification_place(&ask.root()?, common.as_deref())?.give(),
        "in_verification_tree" => git_state::in_verification_tree(&ask.root()?)?.give(),
        "process_start" => git_state::process_start(ask.number("pid")?)?.give(),
        "head" => git_state::head(&ask.root()?)?.give(),
        "path_history" => git_state::path_history(&ask.root()?, ask.text("relative")?)?.give(),
        "historical_versions" => {
            let found = git_state::historical_versions(&ask.root()?, ask.text("relative")?)?;
            found.into_iter().map(|(commit, said)| (commit, bytes(&said))).collect::<Vec<_>>().give()
        }
        _ => return Ok(None),
    }))
}

// A shadow has the entries Python already indexed. An end-to-end question has the original Markdown.
fn entries(ask: &Ask) -> Found<Vec<impl_log::Section>> {
    if let Some(text) = ask.maybe_text("text") {
        return Ok(impl_log::index(text));
    }
    ask.list("entries")?
        .iter()
        .map(|one| {
            let Some([Value::Int(start), Value::Int(end), Value::Text(title)]) = one.list() else {
                return wrong("expected [start, end, title]");
            };
            Ok(impl_log::Section { start: *start as usize, end: *end as usize, title: title.clone() })
        })
        .collect()
}

fn log(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let section = |one: &impl_log::Section| Value::List(vec![one.start.give(), one.end.give(), one.title.give()]);
    let chosen =
        |found: Vec<impl_log::Chosen>| -> Value { found.iter().map(|(one, why)| (section(one), why)).collect::<Vec<_>>().give() };
    let previous = ask.maybe("previous").map(|_| ask.number("previous")).transpose()?.map(|number| number as u64);
    let place = || ask.number("position").map(|position| position as usize);
    Ok(Some(match function {
        "path" => impl_log::path(ask.value("feature")?).give(),
        "index" => Value::List(impl_log::index(ask.text("text")?).iter().map(section).collect()),
        "phase_number" => impl_log::phase_number(place()?, ask.text("title")?).give(),
        "phase_heading" => impl_log::phase_heading(place()?, ask.text("title")?).give(),
        "for_phase" => chosen(impl_log::for_phase(&entries(ask)?, previous)),
        "for_review" => chosen(impl_log::for_review(&entries(ask)?)),
        "pointers" => {
            // `choose` is `phase`, with `previous`, or `review`.
            let review = ask.text("choose")? == "review";
            let choose = |found: &[impl_log::Section]| {
                if review { impl_log::for_review(found) } else { impl_log::for_phase(found, previous) }
            };
            let shown = |log: &str| ask.maybe_text("shown").unwrap_or(log).to_owned();
            impl_log::pointers(&ask.root()?, ask.text("log")?, &choose, &shown, ask.text("what")?).give()
        }
        "budget" => impl_log::budget(&ask.root()?)?.give(),
        "over_budget" => {
            let names = ask.maybe("names").map(|_| ask.texts("names")).transpose()?;
            impl_log::over_budget(&ask.root()?, names.as_deref()).give()
        }
        _ => return Ok(None),
    }))
}
