//! What the panel does with the talks: it starts who follows each one, holds the pipe that tells it what the person does, and reads
//! what is kept. All of them end with the panel, or with their pipe.
use std::collections::HashMap;
use std::ffi::OsStr;
use std::io::{BufRead, BufReader, Read, Write, copy, sink};
use std::os::unix::fs::MetadataExt;
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::mpsc::channel;
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::{cut, from_os, path, unseen, visible};
use held::in_order;
use held::place::Id;
use held::record::{Record, dict, of, seconds, word};
use kernel::git_state::GIT_LOCATION;
use kernel::look;

use crate::end::{delete, dismiss};
use crate::lines::{FILE, after};
use crate::may::May;
use crate::told::Told;
use crate::{Talk, Talks, text};

/// For all to end with it.
const CLOSES: Duration = Duration::from_secs(45);
/// How long an answer waits for news, how many do at once, and between two looks.
const NEWS: Duration = Duration::from_secs(20);
const WAITS: usize = 48;
const STEP: Duration = Duration::from_millis(150);
/// Bytes of `AGENTS.md` that are read, and given.
const LARGEST: u64 = 4_000_000;
const GIVEN: usize = 60_000;
/// Why one rests with nothing to look at.
const QUIET: [&str; 3] = ["rest", "panel", "signal"];
const FIELDS: &str = "id title cli may folder feature step begun why used waits session known";

#[derive(Default)]
struct State {
    open: HashMap<String, Arc<Mutex<ChildStdin>>>,
    alive: usize,
    waiting: usize,
    closed: bool,
}

/// The talks that this panel follows.
#[derive(Default)]
pub struct Held(Arc<(Mutex<State>, Condvar)>);

fn locked<T>(lock: &Mutex<T>) -> MutexGuard<'_, T> {
    lock.lock().unwrap_or_else(PoisonError::into_inner)
}

/// What the agent gets first: where the talk began, and the instructions of the project: its CLI does not load them.
fn first_lines(root: &Path, may: May, from: &str) -> Found<String> {
    let from = from.trim();
    let mut all = Vec::from_iter((!from.is_empty()).then(|| format!("This talk began from:\n{from}")));
    if may.writes()
        && let Some(said) = look::read(&root.join("AGENTS.md"), LARGEST)?
    {
        let said = String::from_utf8_lossy(&said);
        let part = cut(&said, GIVEN);
        let more = if part.len() < said.len() { "\n[It goes on in the file.]" } else { "" };
        all.push(format!("The instructions of this project (AGENTS.md):\n{}{more}", part.trim()));
    }
    Ok(all.join("\n\n").replace('@', "@ ")) // Claude Code reads each `@file` without a question
}

impl Held {
    fn state(&self) -> MutexGuard<'_, State> {
        locked(&self.0.0)
    }

    /// Ends every talk. Whether there was one.
    pub fn close(&self) -> bool {
        let mut state = self.state();
        state.closed = true;
        state.open.clear();
        state.alive > 0
    }

    pub fn stop(&self) {
        self.close();
        drop(self.0.1.wait_timeout_while(self.state(), CLOSES, |state| state.alive > 0));
    }

    /// Tells it to who follows the talk. False: nobody of this panel does.
    fn tell(&self, id: &str, said: &Value) -> Found<bool> {
        let line = format!("{}\n", said.to_json());
        Told::read(line.as_bytes())?;
        let open = self.state().open.get(id).cloned();
        Ok(open.is_some_and(|input| locked(&input).write_all(line.as_bytes()).is_ok()))
    }

    /// Starts who follows a talk, and gives the name of the talk once its CLI works.
    fn start(&self, words: &[String], first: &Value, programs: &OsStr) -> Found<String> {
        let line = format!("{}\n", first.to_json());
        Told::read(line.as_bytes())?;
        let mut command = Command::new(std::env::current_exe()?);
        command.arg("talk").args(words).current_dir("/").env("PATH", programs).env("HARNESS_AGENT", "panel").process_group(0);
        for name in ["ROOT_DIR", "HARNESS_VERIFY_DIR"].iter().chain(&GIT_LOCATION) {
            command.env_remove(name);
        }
        command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        let mut state = self.state();
        if state.closed {
            return wrong("the panel ends");
        }
        let mut child = base::process::start(&mut command)?;
        state.alive += 1;
        drop(state);
        let ((send, heard), all) = (channel(), Arc::clone(&self.0));
        thread::spawn(move || {
            let (mut said, mut why) = (Vec::new(), Vec::new());
            let input = child.stdin.take().map(|mut input| {
                let _ = input.write_all(line.as_bytes()); // one that is gone says why
                Arc::new(Mutex::new(input))
            });
            let _ = child.stdout.take().map(|out| BufReader::new(out).read_until(b'\n', &mut said));
            let id = parse_bytes(&said).map(|said| text(&said, "id").to_owned());
            if let (Some(id), Some(input)) = (&id, &input) {
                let mut state = locked(&all.0);
                if !state.closed {
                    state.open.insert(id.clone(), Arc::clone(input));
                }
                let _ = send.send(Ok(id.clone()));
            }
            let own = input.as_ref().map(Arc::downgrade);
            drop(input); // only the panel holds it, and its end is that of the talk
            if let Some(mut errors) = child.stderr.take() {
                let _ = errors.by_ref().take(4000).read_to_end(&mut why);
                let _ = copy(&mut errors, &mut sink());
            }
            let _ = child.wait();
            let mut state = locked(&all.0);
            state.open.retain(|_, one| own.as_ref().is_none_or(|own| own.as_ptr() != Arc::as_ptr(one)));
            state.alive -= 1;
            all.1.notify_all();
            let _ = send.send(Err(Trouble::Refused(visible(String::from_utf8_lossy(&why).trim(), true))));
        });
        heard.recv().unwrap_or_else(|_| wrong("it did not begin"))
    }

    /// Does what the page asks of a talk of a repository. `folder`: where a new one works. `programs`: a `PATH` without those of a
    /// project. What it gives has `shown` when the person has to see it, and to send it again with that.
    pub fn act(&self, common: &Path, folder: &Path, programs: &OsStr, asked: &Value) -> Found<Value> {
        if in_order() {
            return wrong("this is inside an order or a talk, and only the person uses one");
        }
        let id = text(asked, "id");
        let said = |what: &str, names: &[&str]| {
            let more = names.iter().map(|name| (name.to_string(), of(asked, name).clone()));
            Value::Dict([("do".into(), word(what))].into_iter().chain(more).collect())
        };
        let done = |told: bool| {
            if told { Ok(dict([("id", word(id))])) } else { wrong("this panel does not follow that talk now") }
        };
        match text(asked, "action") {
            "talk-begin" => self.begin(folder, programs, asked, None),
            "talk-say" if *of(asked, "number") != Value::Null => done(self.tell(id, &said("now", &["number"]))?),
            "talk-say" => {
                let (_, record) = Talks::required(common)?.find(id)?;
                let same = [Some(""), record.get("may").text()].contains(&Some(text(asked, "may")));
                if !same && self.state().open.contains_key(id) {
                    return wrong("close the talk before you change what it may do");
                }
                if same && self.tell(id, &said("say", &["text", "now"]))? {
                    return done(true);
                }
                self.begin(folder, programs, asked, Some(&record))
            }
            "talk-take-back" => done(self.tell(id, &said("take-back", &["number"]))?),
            "talk-answer" => done(self.tell(id, &said("answer", &["digest", "yes", "text", "answers", "talk"]))?),
            "talk-stop" if !of(asked, "close").is_true() => done(self.tell(id, &said("stop", &[]))?),
            "talk-stop" => done(self.tell(id, &said("rest", &[]))? || dismiss(common, id)?),
            "talk-delete" => delete(common, id).and_then(|()| done(true)),
            _ => wrong("there is no such action"),
        }
    }

    fn begin(&self, folder: &Path, path_of: &OsStr, asked: &Value, before: Option<&Record>) -> Found<Value> {
        let had = before.and_then(|record| record.get("may").text());
        let may = May::new(had.filter(|_| text(asked, "may").is_empty()).unwrap_or(text(asked, "may")))?;
        let own = before.map(|record| path(record.get("folder").text().unwrap_or_default()));
        let root = own.as_deref().unwrap_or(folder);
        let mut words = vec![format!("--may={}", may.as_str()), format!("--folder={}", from_os(folder.as_os_str()))];
        if before.is_some() {
            words.push(format!("--resume={}", text(asked, "id")));
        } else {
            let more = ["cli", "feature", "step"].into_iter().filter(|name| !text(asked, name).is_empty());
            words.extend(more.map(|name| format!("--{name}={}", text(asked, name))));
        }
        let mut given = String::new();
        // One that goes on with more than it had is seen again, as one that begins.
        if had.is_none_or(|had| had == "read" && may.writes()) {
            given = first_lines(root, may, text(asked, "from"))?;
            let digest = sha256(Value::List(words.iter().chain([&given]).map(word).collect()).to_json().as_bytes());
            if text(asked, "shown") != digest {
                return Ok(dict([
                    ("shown", word(digest)),
                    ("given", word(visible(&given, true))),
                    ("hidden", Value::Int(unseen(&given) as i64)),
                    ("folder", word(from_os(root.as_os_str()))),
                    ("may", word(may.as_str())),
                ]));
            }
        }
        let first = dict([("do", word("say")), ("text", of(asked, "text").clone()), ("given", word(given))]);
        Ok(dict([("id", word(self.start(&words, &first, path_of)?))]))
    }

    /// What the page sees of a talk, but its lines. `person`: it waits for them.
    fn view(&self, id: &Id, record: &Record) -> Vec<(String, Value)> {
        // One whose panel and follower were killed at once says that it still works.
        let runs = !record.running() || self.state().open.contains_key(id.as_str()) || record.runs().unwrap_or(true);
        let state = record.get("state").text().filter(|_| runs).unwrap_or("rests");
        let quiet = record.get("why").text().is_some_and(|why| QUIET.contains(&why));
        let since = ["at", "begun"].into_iter().find_map(|name| seconds(record.get(name).text()?));
        let all = FIELDS.split(' ').map(|name| (name.to_owned(), record.get(name).clone()));
        all.chain([
            ("state".into(), word(state)),
            ("since".into(), since.map_or(Value::Null, Value::Int)),
            ("person".into(), Value::Bool(matches!(state, "asks" | "ended") || state == "rests" && !quiet)),
        ])
        .collect()
    }

    /// The talks of a repository, the newest first. One without a good record is not there.
    pub fn rows(&self, common: &Path) -> Found<Vec<Value>> {
        let Some(talks) = Talks::of(common)? else { return Ok(Vec::new()) };
        let rows = talks.list()?.into_iter().rev();
        Ok(rows.filter_map(|(id, record)| Some(Value::Dict(self.view(&id, &record.ok()?)))).collect())
    }

    /// A talk, and its lines after the number `last`. With none, and as `mark` says, it waits for news.
    pub fn one(&self, common: &Path, name: &str, last: i64, mark: &str) -> Found<Option<Value>> {
        let Some(talks) = Talks::of(common)? else { return Ok(None) };
        let id = Id::of::<Talk>(name)?;
        let can = self.state().waiting < WAITS; // the rest of the panel needs some connections too
        self.state().waiting += 1;
        let said = self.news(&talks, &id, last, mark, Instant::now() + if can { NEWS } else { Duration::ZERO });
        self.state().waiting -= 1;
        match said {
            Err(Trouble::Missing(_)) => Ok(None),
            said => said.map(Some),
        }
    }

    fn news(&self, talks: &Talks, id: &Id, last: i64, mark: &str, until: Instant) -> Found<Value> {
        let place = talks.at(id);
        let mut seen = None;
        loop {
            let stamp = |name| place.join(name).symlink_metadata().ok().map(|said| (said.ino(), said.len(), said.mtime_nsec()));
            let stamp = Some(["talk.json", FILE].map(stamp));
            let ends = Instant::now() >= until || self.state().closed;
            if ends || seen != stamp {
                let record = talks.record(id)?;
                let mut all = self.view(id, &record);
                all.push(("question".into(), record.get("question").clone()));
                let now = sha256(Value::Dict(all.clone()).to_json().as_bytes());
                let (lines, more) = after(&place, last)?;
                if ends || now != mark || !lines.is_empty() {
                    all.push(("mark".into(), word(now)));
                    all.push(("lines".into(), Value::List(lines)));
                    all.push(("more".into(), Value::Bool(more)));
                    return Ok(Value::Dict(all));
                }
                seen = stamp;
            }
            thread::sleep(STEP);
        }
    }
}
