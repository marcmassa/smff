//! Answers one question of the parity tests: reads `{"ask": name, ...}` from its input, and writes the JSON of the answer.
use std::io::Read;

use smff_panel::json::{Json, Object, Value, parse_bytes};
use smff_panel::model::Model;
use smff_panel::probe::{FromJson, field};
use smff_panel::raw::Raw;
use smff_panel::{clock, measures, moments, read, swarm, timeline};
use smff_panel::{digest::sha256, pages::Pages};

fn answer(said: &Value) -> Result<String, String> {
    let text = |name: &str| field::<String>(said, name);
    let raw = || field::<Raw>(said, "raw");
    let now = field::<Option<i64>>(said, "now")?.unwrap_or_else(clock::now);
    let day = field::<Option<String>>(said, "day")?.map(|day| clock::asked(&day)).transpose()?;
    Ok(match text("ask")?.as_str() {
        "limits" => smff_panel::server::limits().as_slice().to_json(),
        "get" | "request" => {
            let projects = smff_panel::projects::Projects::new(&text("root")?).map_err(|why| why.to_string())?;
            let answers = smff_panel::answers::Answers::new(projects.clone(), field(said, "home")?);
            let (code, bytes) = if text("ask")? == "get" {
                smff_panel::server::get_for_probe(&answers, &text("address")?)
            } else {
                smff_panel::server::request_for_probe(&answers, &text("raw")?)
            };
            projects.stop();
            Value::List(vec![Value::Int(code.into()), Value::Text(String::from_utf8(bytes).unwrap())]).to_json()
        }
        "inspect" => {
            let (code, answer) = smff_panel::look::Looks::default().answer(said.get("body").unwrap());
            Value::List(vec![Value::Int(code.into()), answer]).to_json()
        }
        "post" => {
            use smff_panel::http::{Asked, post, read};
            let bytes: Vec<u8> = text("raw")?.chars().map(|c| c as u8).collect();
            let mut from = std::io::BufReader::new(bytes.as_slice());
            let Asked::Whole(request) = read(&mut from).unwrap() else { return Err("broken headers".into()) };
            match post(&request, "127.0.0.1:99", "secret", &mut from) {
                Ok(value) => value.to_json(),
                Err(code) => code.to_string(),
            }
        }
        "names" => {
            use smff_panel::text::{readable, shown, unseen, visible};
            let words: Vec<String> = field(said, "words")?;
            words
                .iter()
                .map(|word| {
                    Value::List(vec![
                        Value::Text(visible(word, false)),
                        Value::Text(visible(word, true)),
                        Value::Text(readable(word)),
                        unseen(word).into(),
                        shown(word).map_or(Value::Null, Value::Text),
                    ])
                })
                .collect::<Vec<_>>()
                .to_json()
        }
        kind @ ("status" | "archive" | "diff") => {
            let tree = field::<Option<String>>(said, "tree")?.unwrap_or_default();
            let args = match kind {
                "status" => vec!["status", "--porcelain"],
                "archive" => vec!["archive", "--format=tar", &tree],
                _ => vec!["diff", "--"],
            };
            smff_panel::panel_git::run(&text("root")?, &args).map_err(|why| why.to_string())?;
            true.to_json()
        }
        "programs" => {
            let mut settings: Vec<String> = field(said, "settings")?;
            settings.retain(|one| one.split_once('\n').is_some_and(|(key, value)| smff_panel::git::runs_program(key, value)));
            settings.to_json()
        }
        "runs" => {
            let roots: Vec<String> = field(said, "roots")?;
            let roots: Vec<_> = roots.iter().map(String::as_str).collect();
            smff_panel::git::runs(&smff_panel::process::Commands::new(1), &roots).map_err(|why| why.to_string())?.to_json()
        }
        "answers" => {
            let projects = smff_panel::projects::Projects::new(&text("root")?).map_err(|why| why.to_string())?;
            let answers = smff_panel::answers::Answers::new(projects.clone(), field(said, "home")?);
            let mut out = String::new();
            let mut object = Object::new(&mut out);
            for path in field::<Vec<String>>(said, "paths")? {
                if answers.names(&path).is_some() {
                    let body = answers.answer(&path, &[]).map_err(|why| why.to_string())?;
                    object.put(&path, &body);
                }
            }
            object.end();
            projects.stop();
            out
        }
        "pages" => {
            let mut out = String::new();
            let mut object = Object::new(&mut out);
            let pages = Pages::new(field::<Option<String>>(said, "home")?.as_deref());
            for address in pages.addresses() {
                let (kind, bytes) = pages.get(address).unwrap();
                object.put(address, &[kind, &sha256(bytes)][..]);
            }
            object.end();
            out
        }
        "read" => read::read(&text("root")?).to_json(),
        "look" => read::look(&raw()?).to_json(),
        "moments" => moments::moments(&Model::new(&raw()?)).to_json(),
        "timeline" => timeline::timeline(&Model::new(&raw()?)).to_json(),
        "waiting" => {
            let raw = raw()?;
            let model = Model::new(&raw);
            moments::waiting(&model, &moments::moments(&model)).to_json()
        }
        "overview" => timeline::overview(&Model::new(&raw()?), now).to_json(),
        "measures" => {
            let raw = raw()?;
            let model = Model::new(&raw);
            measures::measures(&model, &moments::moments(&model), now).to_json()
        }
        "swarm" => swarm::swarm(&raw()?, day, now).to_json(),
        "daily" => {
            let raws = said.get("raws").and_then(Value::list).unwrap_or_default();
            let raws: Vec<(String, Raw)> =
                raws.iter().map(|one| Ok((field(one, "of")?, Raw::from_json(one)?))).collect::<Result<_, String>>()?;
            let raws: Vec<(&str, &Raw)> = raws.iter().map(|(root, raw)| (&**root, raw)).collect();
            swarm::daily(&raws, day, now).to_json()
        }
        ask => return Err(format!("nothing answers {ask}")),
    })
}

fn requests(started: &str, home: &str) {
    use std::sync::Arc;
    let projects = smff_panel::projects::Projects::new(started).unwrap();
    let mut answers = Arc::new(smff_panel::answers::Answers::new(projects.clone(), Some(home.into())));
    let mut planning = None;
    for line in std::io::stdin().lines() {
        let path = line.unwrap();
        // Offline fixtures can supply the result of a render without ever
        // invoking one. These are not panel request paths.
        if path.starts_with('{') {
            let item = smff_panel::json::parse(&path).unwrap();
            let root = item.get("root").unwrap().text().unwrap();
            if item.get("parallel_data").is_some() {
                let together = std::sync::Barrier::new(12);
                let replies = smff_panel::sync::each(&[(); 12], |_| {
                    together.wait();
                    answers.answer("/data", &[]).unwrap().unwrap()
                });
                println!("[{}]", replies.join(","));
                continue;
            }
            if item.get("stop").is_some() {
                smff_panel::server::stop_for_probe(&answers);
                println!("null");
                continue;
            }
            if let Some(raw) = item.get("wire").and_then(Value::text) {
                println!("{}", smff_panel::server::wire_for_probe(&answers, raw).to_json());
                continue;
            }
            if let Some(samples) = item.get("samples").and_then(Value::list) {
                Arc::get_mut(&mut answers).unwrap().samples_for_probe(samples);
            } else if item.get("begin_plan").is_some() {
                // Allow a changed() notification while the fleet reader is still running.
                let answers = Arc::clone(&answers);
                let args = [Some(root.to_owned())];
                planning = Some(std::thread::spawn(move || answers.answer("/plan", &args).unwrap().unwrap()));
            } else if item.get("end_plan").is_some() {
                println!("{}", planning.take().unwrap().join().unwrap());
                continue;
            } else if let Some(result) = item.get("rendered") {
                let age = match item.get("age") {
                    Some(Value::Int(n)) => *n as u64,
                    _ => 0,
                };
                answers.render_for_probe(root, result, age);
            } else if let Some(kind) = item.get("listed").and_then(Value::text) {
                println!("{}", answers.listed_update(root, kind).to_json());
                continue;
            } else {
                projects.changed(root);
            }
            println!("null");
            continue;
        }
        let (path, args) = if path.starts_with('[') {
            let request = smff_panel::json::parse(&path).unwrap();
            let (path, args) = request.list().unwrap().split_first().unwrap();
            (path.text().unwrap().to_string(), args.iter().map(|s| s.text().map(String::from)).collect::<Vec<_>>())
        } else {
            (path, vec![])
        };
        let response = answers
            .names(&path)
            .and_then(|_| answers.answer(&path, &args).unwrap_or_else(|e| Some(format!("{{\"why\": {}}}", e.said().to_json()))));
        println!("{}", response.as_deref().unwrap_or("null"));
    }
    answers.stop();
    projects.stop();
}

// Read multiple projects against one origin so parity can change shallow status
// and main tips between questions without restarting the panel.
fn framework(checkout: &str) {
    let mut origin = smff_panel::framework::Origin::of(checkout).expect("test checkout");
    for line in std::io::stdin().lines() {
        let project = line.unwrap();
        origin.renew().unwrap();
        println!("{}", origin.state(&project).to_json());
    }
}

fn main() {
    if let [_, mode, started] = std::env::args().collect::<Vec<_>>().as_slice()
        && mode == "--admission"
    {
        let projects = smff_panel::projects::Projects::new(started).unwrap();
        let answers = smff_panel::answers::Answers::new(projects.clone(), None);
        smff_panel::server::admission_for_probe(&answers);
        projects.stop();
        return;
    }
    if let [_, mode, started, home] = std::env::args().collect::<Vec<_>>().as_slice()
        && mode == "--requests"
    {
        return requests(started, home);
    }
    if let [_, mode, checkout] = std::env::args().collect::<Vec<_>>().as_slice()
        && mode == "--framework"
    {
        return framework(checkout);
    }

    let mut said = Vec::new();
    let read = std::io::stdin().read_to_end(&mut said).map_err(|error| error.to_string());
    let answer = read.and_then(|_| parse_bytes(&said).ok_or_else(|| "it is not JSON".into())).and_then(|said| answer(&said));
    match answer {
        Ok(answer) => println!("{answer}"),
        Err(why) => {
            eprintln!("probe: {}", why.escape_debug());
            std::process::exit(2);
        }
    }
}
