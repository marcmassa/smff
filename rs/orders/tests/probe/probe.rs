//! Asks this crate from a test, as the command will: a line of JSON for each question, and one for each answer. Nobody installs it.
use std::io::{BufRead, Write, stdin};
use std::path::PathBuf;
use std::process::Stdio;

use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use kernel::events::Listener;
use orders::cli::{Cli, Session, Talk};
use orders::copies::copies;
use orders::follow::Order;
use orders::heard::{Heard, LAST};
use orders::left::{self, Approvals, Left};
use orders::place::{Id, Orders};
use orders::program::Programs;
use orders::record::{May, Record};
use orders::steps::listen;
use orders::stop::stop;
use orders::turn::Turn;

/// Looks for a CLI, and says the words and the environment that it would get. `run`: it is started too, and what it said is read.
fn cli(asked: &Value) -> Found<Value> {
    let text = |name: &str| asked.get(name).and_then(Value::text).unwrap_or_default();
    let is = |name: &str| asked.get(name).is_some_and(Value::is_true);
    let (cli, root) = (Cli::new(text("cli"))?, PathBuf::from(text("root")));
    let programs = Programs::of(&root)?;
    let may = if text("may") == "write" { May::Write } else { May::Read };
    let checked = programs.usable(cli, may, is("new"), &|| !text("stop").is_empty() && PathBuf::from(text("stop")).exists())?;
    if is("change") {
        std::fs::OpenOptions::new().append(true).open(checked.path())?.write_all(b"\n")?;
    }
    let orders = Orders::make(&PathBuf::from(text("common")))?;
    let id = orders.begin()?;
    let session = Session::new(text("session"))?;
    let talk = if is("again") { Talk::Goes(&session) } else { Talk::Begins(Some(&session)) };
    let last = orders.folder().join(id.as_str()).join(LAST);
    let mut command = checked.command(&id, &root, talk, &last)?;
    let word = |said: &std::ffi::OsStr| Value::Text(base::text::from_os(said));
    let mut said = vec![
        ("id".into(), Value::Text(id.as_str().into())),
        ("words".into(), Value::List([command.get_program()].into_iter().chain(command.get_args()).map(word).collect())),
        (
            "env".into(),
            Value::Dict(programs.environment(id.as_str()).iter().map(|(a, b)| (base::text::from_os(a), word(b))).collect()),
        ),
        ("again".into(), Value::Bool(programs.again()?.is_some())),
    ];
    if is("run") {
        let ran = command.stdin(Stdio::null()).output()?;
        let mut heard = Heard::new(cli);
        heard.add(&ran.stdout, true);
        heard.add(&ran.stderr, false);
        let answer = heard.end(&orders, &id).map_or(Value::Null, Value::Text);
        said.extend([
            ("answer".into(), answer),
            ("session".into(), heard.session().map_or(Value::Null, |one| Value::Text(one.as_str().into()))),
        ]);
    }
    Ok(Value::Dict(said))
}

/// An order with a stand-in for its CLI, as the command will begin it. Its record is said once the CLI works, and at the end.
fn follow(asked: &Value) -> Found<u8> {
    let text = |name: &str| asked.get(name).and_then(Value::text).unwrap_or_default();
    let signals = listen()?;
    let (cli, root) = (Cli::new(text("cli"))?, PathBuf::from(text("root")));
    let programs = Programs::of(&root)?;
    let may = if text("may") == "write" { May::Write } else { May::Read };
    let checked = programs.usable(cli, may, false, &|| signals.came())?;
    let orders = Orders::make(&PathBuf::from(text("common")))?;
    let id = orders.begin()?;
    let turn = orders.lock(&root, id.as_str(), may, &copies(&root)?)?;
    let (session, me) = (cli.session()?, i64::from(std::process::id()));
    let word = |said: &str| Value::Text(said.into());
    let record = Record::new(Value::Dict(vec![
        ("id".into(), word(id.as_str())),
        ("cli".into(), word(cli.as_str())),
        ("folder".into(), word(text("root"))),
        ("may".into(), word(may.as_str())),
        ("session".into(), session.as_ref().map_or(Value::Null, |session| word(session.as_str()))),
        ("pid".into(), Value::Int(me)),
        ("since".into(), kernel::git_state::process_start(me)?.map_or(Value::Null, Value::Text)),
        ("result".into(), word("running")),
        ("minutes".into(), asked.get("minutes").cloned().unwrap_or(Value::Null)),
    ]))?;
    if may == May::Write {
        left::begin(&orders, &id, &root, false)?;
    }
    orders.save(&id, &record)?;
    let panel = asked.get("panel").and_then(Value::text).map(std::fs::File::open).transpose()?.map(Into::into);
    let given = text("text").as_bytes().to_vec();
    let order =
        Order { orders: &orders, id: &id, record, root: &root, turn, panel, stopped: &|| signals.came(), text: given, new: None };
    let say = |record: &Record| println!("{}", record.value().to_json());
    let (record, well) = order.run(&checked, Talk::Begins(session.as_ref()), &mut |record| say(record))?;
    say(&record);
    Ok(u8::from(!well))
}

/// What a test starts by its words: the steps of an order, one to follow, a session of its own, and what a verification would do.
fn step(args: &[String]) -> Found<u8> {
    let words: Vec<&str> = args.iter().map(String::as_str).collect();
    match &words[..] {
        ["order", "follow", asked] => follow(&parse(asked).unwrap()),
        ["session", program, more @ ..] => {
            rustix::process::setsid().map_err(std::io::Error::from)?;
            Err(std::os::unix::process::CommandExt::exec(std::process::Command::new(program).args(more)).into())
        }
        ["verify", "--root", _, how, ..] => {
            let note = std::env::var("VERIFIES").unwrap();
            std::fs::write(format!("{note}{how}"), std::process::id().to_string())?;
            std::thread::sleep(std::time::Duration::from_secs(if *how == "--drain" { 90 } else { 5 }));
            Ok(0)
        }
        _ => orders::serve(words[0], &args[1..], None, None).unwrap_or_else(|| wrong("it is not served")),
    }
}

fn answer(asked: &Value, turns: &mut Vec<Turn>) -> Found<Value> {
    let text = |name: &str| asked.get(name).and_then(Value::text).unwrap_or_default();
    let said = |word: &str| Ok(Value::Text(word.into()));
    let (common, root) = (PathBuf::from(text("common")), PathBuf::from(text("root")));
    let entry = asked.get("entry").unwrap_or(&Value::Null);
    match text("do") {
        "new" => said(Orders::make(&common)?.begin()?.as_str()),
        "left" => Ok(match left::left(&common, &root, entry)? {
            None => Value::Null,
            Some(Left::Order) => Value::Text("order".into()),
            Some(Left::Moved) => Value::Text("moved".into()),
        }),
        "trust" => left::trust(&common, &root, entry).map(|()| Value::Null),
        "hear" => {
            let log = [("feature".to_owned(), Value::Text(text("feature").into()))];
            Approvals.receive(&root, "approval recorded", None, Some(&log)).map(|()| Value::Null)
        }
        "lock" => {
            let may = if text("may") == "write" { May::Write } else { May::Read };
            turns.push(Orders::required(&common)?.lock(&root, text("id"), may, &copies(&root)?)?);
            Ok(Value::Null)
        }
        "cli" => cli(asked),
        "save" => {
            let record = Record::new(asked.get("record").cloned().unwrap_or(Value::Null))?;
            Orders::make(&common)?.save(&Id::new(text("id"))?, &record).map(|()| Value::Null)
        }
        "free" => turns.drain(..).try_for_each(Turn::free).map(|()| Value::Null),
        word => {
            let orders = Orders::required(&common)?;
            let (id, record) = orders.find(text("id"))?;
            match word {
                "stop" => {
                    let (record, over) = stop(&orders, &id, &|| false)?;
                    Ok(Value::Dict(vec![("record".into(), record.value().clone()), ("over".into(), Value::Bool(over))]))
                }
                "find" => Ok(record.value().clone()),
                "begin" => left::begin(&orders, &id, &root, asked.get("new").is_some_and(Value::is_true)).map(|()| Value::Null),
                "end" => {
                    let ended = left::end(&orders, &id, &root, record.get("commit").text());
                    let record = record.with([("result", Value::Text("pass".into()))])?.ended(ended.as_ref().ok())?;
                    orders.save(&id, &record)?;
                    Ok(record.value().clone())
                }
                _ => wrong("the probe does not know it"),
            }
        }
    }
}

fn main() -> std::process::ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if !args.is_empty() {
        return step(&args).map_or_else(
            |error| {
                eprintln!("{error}");
                2.into()
            },
            Into::into,
        );
    }
    let mut turns = Vec::new();
    for line in stdin().lock().lines() {
        let asked = parse(&line.unwrap()).unwrap();
        let said = answer(&asked, &mut turns)
            .unwrap_or_else(|error| Value::Dict(vec![("error".into(), Value::Text(error.to_string()))]));
        println!("{}", said.to_json());
    }
    0.into()
}
