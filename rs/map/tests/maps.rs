//! Whole projects, that are only in memory: what is asked to the reader is all that a map can open.
use std::cell::RefCell;
use std::collections::HashMap;
use std::time::{Duration, Instant};

use base::json::{Json, Value, parse};
use map::{Commit, Graph, Project, Unread, declares, graph};

const TODAY: i64 = 20_000;
type Files<'a> = &'a [(&'a str, &'a str)];

struct Made {
    graph: Graph,
    asked: Vec<String>,
}

fn made(files: Files, map: &str, commits: &[Commit]) -> Made {
    let said: HashMap<&str, &str> = files.iter().copied().collect();
    let names: Vec<String> = files.iter().map(|(name, _)| (*name).to_owned()).collect();
    let asked = RefCell::new(Vec::new());
    let read = |name: &str| {
        asked.borrow_mut().push(name.to_owned());
        match said.get(name) {
            Some(&"BIG") => Err(Unread::Big),
            Some(text) => Ok(text.as_bytes().to_vec()),
            None => Err(Unread::Closed),
        }
    };
    let map = parse(map);
    let project = Project { name: "whole", files: &names, commits: Some(commits), read: &read, map: map.as_ref(), today: TODAY };
    let graph = graph(&project);
    Made { graph, asked: asked.into_inner() }
}

impl Made {
    fn list(&self, name: &str) -> &[Value] {
        self.graph.answer().get(name).unwrap().list().unwrap()
    }

    fn piece(&self, id: &str) -> &Value {
        self.list("pieces").iter().find(|one| one.get("id").unwrap().text() == Some(id)).unwrap_or_else(|| panic!("no {id}"))
    }

    fn said(&self, id: &str, what: &str) -> String {
        self.piece(id).get(what).unwrap().to_json()
    }

    /// `id kind tech`, in order of their names.
    fn pieces(&self) -> Vec<String> {
        let word = |one: &Value, name: &str| one.get(name).unwrap().text().unwrap().to_owned();
        let mut all: Vec<String> = self
            .list("pieces")
            .iter()
            .map(|one| format!("{} {} {}", word(one, "id"), word(one, "kind"), word(one, "tech")))
            .collect();
        all.sort();
        all
    }

    /// `from > to`, with a `?` when it is deduced.
    fn uses(&self) -> Vec<String> {
        let one = |ends: &[Value]| {
            let word = |place: usize| ends[place].text().unwrap();
            format!("{} > {}{}", word(0), word(1), if word(2) == "deduced" { "?" } else { "" })
        };
        self.list("uses").iter().map(|ends| one(ends.list().unwrap())).collect()
    }

    fn problems(&self) -> String {
        self.graph.answer().get("problems").unwrap().to_json()
    }
}

#[test]
fn rust_with_a_workspace() {
    let found = made(
        &[
            (
                "Cargo.toml",
                "[workspace]\nmembers = [\"*\"]\n[workspace.dependencies]\ncore = { path = \"libs/core\" }\naxum = \"1\"\n",
            ),
            ("server/Cargo.toml", "[package]\nname = \"server\"\n[dependencies]\ncore.workspace = true\naxum.workspace = true\n"),
            ("server/src/main.rs", ""),
            (
                "libs/core/Cargo.toml",
                "[package]\nname = \"core\"\n[target.'cfg(unix)'.dependencies]\nlow = { path = \"../low\" }\n[dev-dependencies]\nkit = { path = \"../kit\" }\n",
            ),
            ("libs/core/src/lib.rs", ""),
            ("libs/low/Cargo.toml", "[package]\nname = \"low\"\n"),
            ("libs/kit/Cargo.toml", "[package]\nname = \"kit\"\n"),
            ("server/tests/fixtures/one/Cargo.toml", "not toml"),
        ],
        "",
        &[],
    );
    assert_eq!(found.pieces(), ["libs/core module Rust", "libs/low module Rust", "server app Rust"]);
    assert_eq!(found.uses(), ["libs/core > libs/low", "server > libs/core"]);
    assert_eq!(found.problems(), "[]");
}

#[test]
fn python_and_go() {
    let found = made(
        &[
            (
                "api/pyproject.toml",
                "[project]\nname = \"the-api\"\ndependencies = [\"FastAPI>=1\", \"kit\"]\n[tool.uv.sources]\nkit = { workspace = true }\n",
            ),
            ("kit/pyproject.toml", "[project]\nname = \"kit\"\n"),
            ("job/requirements.txt", "# one\nrequests==2 # why\n-e ../kit\n"),
            ("lint/pyproject.toml", "[tool.ruff]\nline-length = 100\n"),
        ],
        "",
        &[],
    );
    assert_eq!(found.pieces(), ["api app Python", "job app Python", "kit module Python"]);
    assert_eq!(found.uses(), ["api > kit", "job > kit"]);

    let found = made(
        &[
            ("go.work", "go 1.24\nuse (\n  ./cmd\n  ./lib\n)\n"),
            (
                "cmd/go.mod",
                "module example.org/x/cmd // it\n\nrequire (\n\tgithub.com/lib/pq v1.0.0\n)\nreplace example.org/x/old => ../old\n",
            ),
            (
                "cmd/main.go",
                "package main\n\nimport (\n\t\"net/http\"\n\tl \"example.org/x/lib/v2/part\"\n)\n\nfunc main() { http.ListenAndServe(\":1\", nil) }\n",
            ),
            ("lib/go.mod", "module example.org/x/lib/v2\n"),
            ("lib/part/a.go", "package part\n"),
            ("old/go.mod", "module example.org/x/old\n"),
        ],
        "",
        &[],
    );
    assert_eq!(found.pieces(), ["cmd app Go", "lib module Go", "old module Go"]);
    assert_eq!(found.uses(), ["cmd > lib", "cmd > old"]);
}

const SEVERAL: Files = &[
    ("web/package.json", "\u{feff}{\"name\": \"@x/web\", \"dependencies\": {\"react\": \"1\", \"@x/kit\": \"*\"}}"),
    ("web/src/main.tsx", ""),
    ("kit/package.json", r#"{"name": "@x/kit", "devDependencies": {"typescript": "5"}}"#),
    ("api/pyproject.toml", "\u{feff}[project]\nname = \"api\"\ndependencies = [\"flask\", \"sqlalchemy[asyncio]>=2\"]\n"),
    ("api/app.py", ""),
    ("api/Dockerfile", ""),
    (
        "deploy/compose.yaml",
        "services:\n  api:\n    build: ../api\n    depends_on: [cache]\n  jobs:\n    build: ../api\n  db:\n    image: postgres:16\n  cache:\n    image: redis:7\n  watch:\n    image: x/postgres-exporter\n",
    ),
    ("qa/compose.yaml", "services:\n  other:\n    image: mysql\n"),
];

#[test]
fn several_languages_with_what_is_deduced() {
    let commits = [
        Commit {
            at: TODAY * 86_400 + 5,
            text: "Now\u{1b}[2J",
            files: vec!["web/src/main.tsx", "web/package.json", "api/app.py"],
        },
        Commit { at: (TODAY - 20) * 86_400, text: "First", files: vec!["web/package.json"] },
        Commit { at: (TODAY - 21) * 86_400, text: "Before", files: vec!["web/package.json", "kit/package.json"] },
    ];
    let found = made(SEVERAL, "", &commits);
    let wanted = [
        "api app Python",
        "kit module TypeScript",
        "service:jobs app Python",
        "store:cache store Redis",
        "store:db store PostgreSQL",
        "web ui React",
    ];
    assert_eq!(found.pieces(), wanted);
    let wanted = ["api > store:cache", "api > store:db?", "service:jobs > store:db?", "web > api?", "web > kit"];
    assert_eq!(found.uses(), wanted);
    assert_eq!(found.said("web", "column"), "0");
    assert_eq!(found.said("store:db", "column"), "3");
    assert_eq!(found.said("web", "days"), format!("[1, {}1]", "0, ".repeat(19)));
    assert!(found.said("web", "last").contains("Now") && !found.said("web", "last").contains("\\u001b"));
    assert!(found.said("kit", "last").contains("Before"));
    assert_eq!(found.said("service:jobs", "files"), found.said("api", "files"));
}

#[test]
fn a_broken_file_is_named_and_the_rest_is_drawn() {
    let files = [
        ("a/Cargo.toml", "[package\n"),
        ("b/package.json", "{,}"),
        ("c/pyproject.toml", "x"),
        ("d/go.mod", "nothing"),
        ("e/requirements.txt", "BIG"),
        ("compose.yml", "services:\n  - a\n"),
        ("f/Cargo.toml", "[package]\nname = \"f\"\n"),
    ];
    let found = made(&files, "", &[]);
    assert_eq!(found.pieces(), ["f module Rust"]);
    for file in ["a/Cargo.toml", "b/package.json", "c/pyproject.toml", "d/go.mod", "compose.yml"] {
        assert!(found.problems().contains(&format!(r#"{{"file": "{file}", "why": "broken"}}"#)), "{file}");
    }
    assert!(found.problems().contains(r#"{"file": "e/requirements.txt", "why": "big"}"#));
}

#[test]
fn a_project_that_declares_nothing_can_say_it() {
    let files = [("src/one.java", ""), ("web/page.js", ""), ("README.md", "")];
    let found = made(&files, "", &[]);
    assert_eq!((found.pieces().len(), found.problems().as_str()), (0, "[]"));
    let found =
        made(&files, r#"{"names": {"src": "Server"}, "kinds": {"src": "app", "web": "ui"}, "uses": [["web", "src"]]}"#, &[]);
    assert_eq!(found.pieces(), ["src app Java", "web ui JavaScript"]);
    assert_eq!(
        (found.uses(), found.said("src", "name"), found.problems()),
        (vec!["web > src".into()], "\"Server\"".into(), "[]".into())
    );
}

fn many() -> Vec<(String, String)> {
    let mut files = Vec::new();
    for app in ["one", "two", "three", "four"] {
        files.push((format!("apps/{app}/Cargo.toml"), format!("[dependencies]\na = {{ path = \"../../modules/{app}/service\" }}\nk = {{ path = \"../../common/kernel\" }}\n[package]\nname = \"{app}\"\n")));
        files.push((format!("apps/{app}/src/main.rs"), String::new()));
        for part in ["domain", "service", "adapters/http", "adapters/store", "conformance"] {
            let to = if part == "service" { "../domain" } else { "../../../common/kernel" };
            files.push((format!("modules/{app}/{part}/Cargo.toml"), format!("[package]\nname = \"{app}-{part}\"\n[dependencies]\nx = {{ path = \"{to}\" }}\nk = {{ path = \"../../../common/kernel\" }}\n")));
        }
    }
    files.push(("common/kernel/Cargo.toml".into(), "[package]\nname = \"kernel\"\n".into()));
    files.push(("common/log/Cargo.toml".into(), "[package]\nname = \"log\"\n".into()));
    files
}

fn borrowed(files: &[(String, String)]) -> Vec<(&str, &str)> {
    files.iter().map(|(name, said)| (name.as_str(), said.as_str())).collect()
}

#[test]
fn above_24_the_folders_join_them() {
    let files = many();
    let found = made(&borrowed(&files), "", &[]);
    let wanted = [
        "apps/four app Rust",
        "apps/one app Rust",
        "apps/three app Rust",
        "apps/two app Rust",
        "common shared Rust",
        "modules/four module Rust",
        "modules/one module Rust",
        "modules/three module Rust",
        "modules/two module Rust",
    ];
    assert_eq!(found.pieces(), wanted);
    assert!(found.uses().contains(&"apps/one > modules/one".into()) && !found.uses().contains(&"apps/one > common".into()));
    assert!(found.graph.answer().get("hidden_uses").unwrap().to_json().contains(r#"["apps/one", "common", "declared"]"#));
    assert!(found.said("modules/one", "inside").contains(r#"["adapters/http", 1]"#));

    // All in one folder: apart while they fit in two maps, for one piece says nothing; and then one.
    for (packages, pieces) in [(25, 25), (48, 48), (49, 1)] {
        let files: Vec<_> =
            (0..packages).map(|one| (format!("packages/p{one}/package.json"), format!(r#"{{"name": "p{one}"}}"#))).collect();
        assert_eq!(made(&borrowed(&files), "", &[]).pieces().len(), pieces);
    }
}

#[test]
fn a_piece_that_the_project_names_keeps_what_was_said_when_others_are_joined() {
    let mut files: Vec<_> =
        (0..30).map(|one| (format!("apps/p{one}/package.json"), format!(r#"{{"name": "p{one}"}}"#))).collect();
    files.push(("apps/package.json".into(), r#"{"name": "apps", "dependencies": {"p1": "1"}}"#.into()));
    files.push(("web/package.json".into(), r#"{"name": "web", "dependencies": {"react": "1", "p2": "1"}}"#.into()));
    let found = made(&borrowed(&files), r#"{"names": {"apps": "Mine"}, "kinds": {"apps": "store"}}"#, &[]);
    assert_eq!(found.pieces(), ["apps store JavaScript", "web ui React"]);
    assert_eq!((found.said("apps", "name"), found.said("apps", "files")), ("\"Mine\"".into(), "31".into()));
    assert_eq!(found.uses(), ["web > apps"]);
    // And one of them that has a name is not joined with the others.
    let found = made(&borrowed(&files), r#"{"names": {"apps/p3": "Third"}}"#, &[]);
    assert_eq!(found.pieces(), ["apps module JavaScript", "apps/p3 module JavaScript", "web ui React"]);
    assert_eq!(found.said("apps/p3", "name"), "\"Third\"");
    // Nor is its kind lost where the folder would be the shared code.
    let mut files: Vec<_> =
        (0..25).map(|one| (format!("libs/p{one}/package.json"), format!(r#"{{"name": "p{one}"}}"#))).collect();
    files.push(("libs/package.json".into(), r#"{"name": "libs"}"#.into()));
    let user = |one: &str| (format!("{one}/x/package.json"), format!(r#"{{"name": "{one}", "dependencies": {{"p1": "1"}}}}"#));
    files.extend(["a", "b", "c", "d"].map(user));
    let found = made(&borrowed(&files), r#"{"names": {"libs": "Mine"}, "kinds": {"libs": "app"}}"#, &[]);
    assert_eq!((found.said("libs", "name"), found.said("libs", "kind")), ("\"Mine\"".into(), "\"app\"".into()));
}

/// So many packages, two in each folder, that use so many others.
fn net(packages: usize, uses: usize) -> Vec<(String, String)> {
    let one = |one: usize| {
        let uses: Vec<String> = (0..uses).map(|other| format!("\"p{}\": \"1\"", (one + other * 7 + 1) % packages)).collect();
        let said = format!(r#"{{"name": "p{one}", "dependencies": {{{}}}}}"#, uses.join(", "));
        (format!("g{}/a/p{one}/package.json", one / 2), said)
    };
    (0..packages).map(one).collect()
}

#[test]
fn five_thousand_files_with_every_package_using_every_other() {
    // Keep all 120 pieces separate, so grouping cannot hide the cost of finding alternate paths.
    let mut files = net(120, 120);
    for (i, (name, _)) in files.iter_mut().enumerate() {
        *name = format!("p{i}/package.json");
    }
    for i in files.len()..5000 {
        files.push((format!("p{}/src/f{i}.js", i % 120), String::new()));
    }
    let files = borrowed(&files);
    let start = Instant::now();
    let found = made(&files, "", &[]);
    let elapsed = start.elapsed();
    assert_eq!(found.list("pieces").len(), 120);
    assert_eq!(found.list("uses").len() + found.list("hidden_uses").len(), 120 * 119);
    assert!(elapsed < Duration::from_secs(2), "{elapsed:?}");
}

#[test]
fn a_project_with_many_connections_keeps_no_core_busy() {
    let files = net(2000, 40);
    let from = Instant::now();
    let found = made(&borrowed(&files), "", &[]);
    // It took 14 seconds, and more without optimizing.
    assert!(from.elapsed() < Duration::from_secs(10), "{:?}", from.elapsed());
    assert_eq!(found.list("pieces").len(), 120);
    let mut files = net(400, 300);
    files.iter_mut().for_each(|(name, _)| name.insert_str(0, "all/"));
    let found = made(&borrowed(&files), "", &[]);
    assert_eq!((found.list("pieces").len(), found.problems().as_str()), (1, r#"[{"file": "", "why": "many"}]"#));
}

#[test]
fn a_pattern_with_too_many_braces_is_of_nothing() {
    let files = many();
    let graph = made(&borrowed(&files), "", &[]).graph;
    let from = Instant::now();
    for long in ["{a,b}".repeat(12_000), format!("apps/one/{}", "x".repeat(1000)), "apps/one/".to_owned() + &"{a}".repeat(9)] {
        assert!(graph.owned([long.as_str()]).is_empty());
    }
    assert!(from.elapsed() < Duration::from_secs(5));
    assert_eq!(graph.owned([("apps/one/".to_owned() + &"{a}".repeat(8)).as_str()]).len(), 1);
}

#[test]
fn what_the_project_says_wins() {
    let map = r#"{"names": {"web": "Page", "store:db": "Data", "gone": "x", "kit": 3}, "kinds": {"kit": "shared", "api": "engine"},
        "groups": {"Back": ["api", "service:jobs"], "Empty": ["none"]}, "uses": [["kit", "store:db"], ["web"], ["web", "/etc"]],
        "hide": ["store:cache", "../out"], "other": 1}"#;
    let found = made(SEVERAL, map, &[]);
    assert_eq!(found.pieces(), ["group:Back app Python", "kit shared TypeScript", "store:db store PostgreSQL", "web ui React"]);
    assert_eq!(found.uses(), ["group:Back > store:db?", "kit > store:db", "web > group:Back?", "web > kit"]);
    assert_eq!((found.said("web", "name"), found.said("store:db", "name")), ("\"Page\"".into(), "\"Data\"".into()));
    for what in ["other", "hide[1]", "names.gone", "names.kit", "kinds.api", "groups.Empty[0]", "uses[1]", "uses[2]"] {
        let wanted = format!(r#"{{"file": ".agents/agentic.json", "why": "value", "what": "map.{what}"}}"#);
        assert!(found.problems().contains(&wanted), "{what}: {}", found.problems());
    }
    assert!(made(SEVERAL, "[]", &[]).problems().contains(r#""what": "map""#));
    assert_eq!(made(SEVERAL, "[]", &[]).pieces().len(), 6);
}

#[test]
fn nothing_outside_the_list_is_asked() {
    let files = [
        (
            "Cargo.toml",
            "[package]\nname = \"a\"\nbuild = \"build.rs\"\n[dependencies]\nout = { path = \"../../../etc\" }\nabs = { path = \"/etc\" }\n",
        ),
        ("build.rs", "fn main() { std::process::Command::new(\"touch\"); }"),
        ("web/package.json", r#"{"name": "w", "scripts": {"preinstall": "touch x"}, "dependencies": {"y": "file:../../.."}}"#),
        ("api/requirements.txt", "-r /etc/passwd\n-e ../../../etc\n$(touch x)\n"),
        (
            "compose.yaml",
            "services:\n  a:\n    build: ../../..\n    env_file: /etc/passwd\n  b:\n    build: https://example.org/x.git\n  c:\n    build: ${HOME}\n",
        ),
        ("node_modules/x/package.json", "{}"),
        (".hidden/package.json", "{}"),
    ];
    let found = made(&files, "", &[]);
    let names: Vec<String> = files.iter().map(|(name, _)| (*name).to_owned()).collect();
    let declared: Vec<&str> = declares(&names).collect();
    assert_eq!(declared, ["Cargo.toml", "web/package.json", "api/requirements.txt", "compose.yaml"]);
    assert_eq!(found.asked.len(), declared.len());
    assert!(found.asked.iter().all(|one| declared.contains(&one.as_str())));
    assert_eq!(found.uses(), Vec::<String>::new());
    assert_eq!(found.said("service:a", "files"), "0");
}

#[test]
fn a_path_says_its_piece() {
    let files = many();
    let graph = made(&borrowed(&files), "", &[]).graph;
    assert_eq!(graph.piece("modules/one/domain/src/new.rs"), Some("modules/one"));
    assert_eq!(graph.piece("docs/x.md"), None);
    let of = |paths: &[&str]| graph.owned(paths.iter().copied()).into_iter().map(str::to_owned).collect::<Vec<_>>();
    assert_eq!(of(&["apps/{one,two}/src/*.rs", "common/log/"]), ["apps/one", "apps/two", "common"]);
    assert_eq!(of(&["modules/"]), ["modules/four", "modules/one", "modules/three", "modules/two"]);
    assert_eq!(of(&["modules/README.md", "Cargo.*", "*", &"{a,b}".repeat(40)]), Vec::<String>::new());
    let whole = made(&[("Cargo.toml", "[package]\nname = \"a\"\n")], "", &[]).graph;
    assert_eq!((whole.piece("src/a.rs"), whole.piece("docs/a.md"), whole.piece(".agents/a")), (Some("."), None, None));
}

#[test]
fn five_thousand_files_in_two_seconds() {
    let mut files = many();
    for one in 0..400 {
        let uses: Vec<String> = (0..20).map(|other| format!("\"p{}\": \"1\"", (one * 7 + other) % 400)).collect();
        files.push((
            format!("js/g{}/p{one}/package.json", one % 40),
            format!(r#"{{"name": "p{one}", "dependencies": {{{}}}}}"#, uses.join(", ")),
        ));
    }
    for one in files.len()..5000 {
        files.push((format!("js/g{}/p{}/src/f{one}.ts", one % 40, one % 400), String::new()));
    }
    let commits: Vec<Commit> = (0..500)
        .map(|one| Commit {
            at: TODAY * 86_400 - one * 3000,
            text: "x",
            files: files.iter().skip(1000).take(100).map(|(name, _)| name.as_str()).collect(),
        })
        .collect();
    let files = borrowed(&files);
    let from = Instant::now();
    let found = made(&files, "", &commits);
    assert!(from.elapsed() < Duration::from_secs(2), "{:?}", from.elapsed());
    assert!(found.pieces().len() <= 24);
}
