//! Exercise one instance of the read-only panel without opening a socket.
use smff_panel::{answers::Answers, json::Json, projects::Projects};

fn main() {
    let mut args = std::env::args().skip(1);
    let root = args.next().unwrap();
    let projects = Projects::new(&root).unwrap();
    let answers = Answers::new(projects.clone(), None);
    match args.next().as_deref() {
        Some("tip") => {
            assert_eq!(answers.names("/tip"), Some(&["project"][..]));
            let response = answers.answer("/tip", &[args.next()]).unwrap();
            let commit = response.as_ref().map(|text| {
                let tip = smff_panel::json::parse(text).unwrap();
                tip.get("commit").unwrap().text().map(str::to_string)
            });
            assert_eq!(answers.listed_commit(&root), commit);
            println!("{}", response.as_deref().unwrap_or("null"));
        }
        Some("open") => println!("{}", smff_panel::open::open_in(&root, args.next().as_deref() == Some("1")).to_json()),
        Some("report") => {
            let detail = answers.answer("/report", &[args.next()]).unwrap();
            let other = args.next().unwrap();
            println!(
                "[{},{},{}]",
                detail.as_deref().unwrap_or("null"),
                answers.listed_reports(&root).to_json(),
                answers.listed_reports(&other).to_json()
            );
        }
        _ => panic!("unknown query"),
    }
    projects.stop();
}
