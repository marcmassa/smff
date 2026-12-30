//! FEAT-025 R3. A throwaway repository for the actual activity writer. Never point it at the checkout.
use std::cell::RefCell;
use std::fs::{self, File};
use std::os::unix::fs::symlink;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

use base::error::wrong;
use base::json::{self, Json};
use kernel::events::Fields;

use super::*;

struct Project(PathBuf);

impl Drop for Project {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

impl Project {
    fn new() -> Self {
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let id = NEXT.fetch_add(1, Ordering::Relaxed);
        let root = std::env::temp_dir().join(format!("insight-{}-{id}", std::process::id()));
        fs::create_dir(&root).expect("temporary folder");
        let project = Self(root);
        project.git(&["init", "-q"]);
        fs::create_dir_all(project.0.join(".agents/schemas")).expect("catalogue folder");
        project.put(
            optional::CATALOGUE,
            r#"{"format_version":1,"modules":{"insight":{
            "purpose":"results","paths":[],"settings":[],"commands":[],"listeners":["activity"]}}}"#,
        );
        project.put(optional::MANIFEST, r#"{"checks":{"test_reports":["**/*.xml","out/*.xml"]}}"#);
        project
    }

    fn git(&self, args: &[&str]) -> String {
        let result = git_state::git(&self.0, args, None).expect("git");
        assert!(result.well(), "{}", String::from_utf8_lossy(&result.errors));
        result.text().trim().to_owned()
    }

    fn put(&self, path: &str, data: &str) {
        fs::write(self.0.join(path), data).expect("fixture");
    }

    fn lines(&self) -> Vec<Value> {
        fs::read_to_string(self.0.join(".git/smff/tests.jsonl"))
            .expect("tests log")
            .lines()
            .map(|line| json::parse(line).expect("line of JSON"))
            .collect()
    }
}

#[test]
fn r3_an_orders_final_text_is_a_report_without_a_question() {
    let p = Project::new();
    let root = p.0.canonicalize().expect("project");
    let name = crate::keep_order_report(&root, b"All done", "driver", Some("F-1"), "o-1").expect("order report");
    assert!(name.ends_with("-answer-of-driver.md"));
    let text = fs::read_to_string(root.join(".git/smff/reports").join(name)).expect("saved report");
    assert!(text.contains("\nfeature: F-1\norder: o-1\n---\nAll done"));
    assert!(!text.contains("ask:"));
}

#[test]
fn r3_local_counts_join_nested_suites_and_teardown_errors_without_output_or_paths() {
    let p = Project::new();
    let home = std::env::home_dir().expect("home");
    let xml = format!(
        r#"<?xml version="1.0" encoding="UTF-8"?>
        <testsuites><testsuite name="{}/api" tests="100" failures="0" time="4.25">
          <testsuite name="inside"><testcase classname="http" name="read &amp; write" time="3.5"/>
          <testcase classname="http" name="read &amp; write"><error>private message</error></testcase></testsuite>
          <testcase name="disabled" status="notrun" time="1000"/>
          <testcase name="{}/private/case&#x32;" time="0.1255"><failure><![CDATA[private text]]></failure></testcase>
          <system-out>private output</system-out>
        </testsuite></testsuites>"#,
        p.0.display(),
        home.display()
    );
    fs::create_dir_all(p.0.join("out/inner")).expect("out");
    p.put("out/inner/one.xml", &xml);
    p.put("out/copy.xml", &xml);
    p.put("other.xml", "<testsuite name='api'><testcase name='ok' time='1.25'/></testsuite>");
    let said = record_tests(&p.0, UNIX_EPOCH).expect("note");
    assert_eq!(said, "test reports: suites recorded: 1; left out: 1 the same as another");
    let lines = p.lines();
    assert_eq!(lines.len(), 1);
    let line = &lines[0];
    assert!(!line.to_json().contains("private"));
    assert_eq!(line.get("suite").and_then(Value::text), Some("api"));
    for (field, n) in [("tests", 4), ("failed", 2), ("skipped", 1)] {
        assert_eq!(line.get(field), Some(&Value::Int(n)));
    }
    assert_eq!(line.get("seconds"), Some(&Value::Float(5.5)));
    assert_eq!(line.get("failures"), json::parse(r#"["case2","http::read & write"]"#).as_ref());
    assert_eq!(line.get("slowest"), json::parse(r#"[["http::read & write",3.5],["ok",1.25],["case2",0.126]]"#).as_ref());
    assert!(!p.0.join(".git/smff/activity.jsonl").exists());
}

#[test]
fn r3_an_untrusted_report_is_whole_or_absent() {
    let names = junit::Names::new(Path::new("/p"), Path::new("/p"));
    let good = "<testsuite><testcase name='ok'/></testsuite>";
    let bad = [
        format!("<!DOCTYPE testsuite [<!ENTITY x 'private'>]>{good}"),
        format!("{good}<testsuite/>"),
        format!("{good}<!-- no end"),
        "<testsuite><testcase name='ok'/><oops></testsuite>".into(),
        "<testsuite><testcase name='x' name='twice'/></testsuite>".into(),
        "<testsuite><testcase name='&other;'/></testsuite>".into(),
        "<testsuite>&#0;</testsuite>".into(),
        "<project><testcase/></project>".into(),
        format!("<testsuite>{}{}</testsuite>", "<a>".repeat(100), "</a>".repeat(100)),
        format!("<testsuite name='{}'/>", "x".repeat(2_000_000)),
        format!("<testsuite>{}</testsuite>", (0..MOST).map(|i| format!("<n{i}/>")).collect::<String>()),
    ];
    for (i, data) in bad.iter().enumerate() {
        assert!(junit::read(data.as_bytes(), "x", &names, Instant::now() + BUDGET).is_err(), "{i}");
    }
    assert_eq!(junit::read(good.as_bytes(), "x", &names, Instant::now()).err(), Some(LATE));
}

#[test]
fn r3_hidden_linked_stale_large_and_future_files_never_count() {
    let p = Project::new();
    let root = &p.0;
    let xml = "<testsuite><testcase/></testsuite>";
    for folder in [".hidden", "node_modules"] {
        fs::create_dir(root.join(folder)).expect("folder");
        p.put(&format!("{folder}/a.xml"), xml);
    }
    symlink(".hidden", root.join("linked")).expect("link");
    symlink(".hidden/a.xml", root.join("linked.xml")).expect("link");
    for (name, time) in [("old.xml", UNIX_EPOCH), ("future.xml", SystemTime::now() + BUDGET)] {
        p.put(name, xml);
        File::open(root.join(name)).expect("report").set_modified(time).expect("time");
    }
    File::create(root.join("huge.xml")).expect("file").set_len(20_000_001).expect("size");
    let said = record_tests(root, UNIX_EPOCH).expect("note");
    for why in ["suites recorded: 0", "1 not a plain file", "2 not of this run", "1 over 20 MB"] {
        assert!(said.contains(why), "{said}");
    }
    p.put(optional::MANIFEST, r#"{"checks":{"test_reports":["../outside.xml"]}}"#);
    assert!(record_tests(root, UNIX_EPOCH).expect("note").contains("inside the project"));
    assert!(!root.join(".git/smff/tests.jsonl").exists());
}

#[test]
fn r3_no_tree_for_dirty_code_or_a_commit_newer_than_the_run() {
    let p = Project::new();
    p.put("code", "first");
    p.git(&["add", "-A"]);
    p.git(&[
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "user.name=Test",
        "-c",
        "user.email=t@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "test fixture",
    ]);
    let expected = p.git(&["rev-parse", "HEAD^{tree}"]);
    let since = SystemTime::now() - Duration::from_secs(1);
    let since = since.max(UNIX_EPOCH + Duration::from_secs(p.git(&["log", "-1", "--format=%ct"]).parse().expect("time")));
    p.put("new.xml", "<testsuite><testcase name='ok'/></testsuite>");
    record_tests(&p.0, since);
    record_tests(&p.0, UNIX_EPOCH);
    p.put("code", "changed");
    record_tests(&p.0, since);
    let lines = p.lines();
    assert_eq!(lines.len(), 3);
    assert_eq!(lines[0].get("tree"), Some(&Value::Text(expected)));
    assert_eq!(lines[1].get("tree"), Some(&Value::Null));
    assert_eq!(lines[2].get("tree"), Some(&Value::Null));
}

#[derive(Default)]
struct Writer {
    names: RefCell<Vec<String>>,
    refuse: bool,
}

impl Listener for Writer {
    fn place(&self) -> (&'static str, &'static str) {
        log::Activity.place()
    }
    fn receive(&self, _: &Path, event: &str, properties: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        assert!(properties.is_none());
        assert_eq!(event, EVENT);
        let fields = Value::Dict(log.expect("local fields").to_vec());
        self.names.borrow_mut().push(fields.get("suite").and_then(Value::text).expect("suite").into());
        if self.refuse { wrong("held") } else { Ok(()) }
    }
}

#[test]
fn r3_failures_then_slowest_first_and_a_held_log_stops_at_one_attempt() {
    let p = Project::new();
    let mut xml = String::from("<testsuites><testsuite name='broken'><testcase><error/></testcase></testsuite>");
    for n in 0..101 {
        xml.push_str(&format!("<testsuite name='s{n}'><testcase time='{n}'/></testsuite>"));
    }
    p.put("all.xml", &(xml + "</testsuites>"));
    for refuse in [false, true] {
        let writer = Writer { refuse, ..Writer::default() };
        let said = collect(&p.0, UNIX_EPOCH, &writer).expect("read").expect("note");
        let names = writer.names.into_inner();
        assert_eq!(names[0], "broken");
        assert!(said.contains("2 suites past the first 100"));
        if refuse {
            assert_eq!(names.len(), 1);
            assert!(said.contains("100 suites not written"));
        } else {
            assert_eq!(names.len(), 100);
            assert_eq!(names[1], "s100");
            assert_eq!(names[99], "s2");
        }
    }
}

#[test]
fn r3_compact_names_keep_distinct_failures_and_only_the_longest_times() {
    let prefix = "é".repeat(210);
    let cases: String = (0..55).map(|i| format!("<testcase name='{prefix}{i}' time='{i}'><failure/></testcase>")).collect();
    let data = format!("<testsuite>{cases}<testcase name='unknown' time='NaN'/></testsuite>");
    let names = junit::Names::new(Path::new("/p"), Path::new("/p"));
    let mut suites = junit::read(data.as_bytes(), "x", &names, Instant::now() + BUDGET).expect("report");
    let fields = Value::Dict(suites.remove("x").expect("x").fields("x".into(), &Value::Null));
    assert_eq!(fields.get("failed"), Some(&Value::Int(55)));
    let slow = fields.get("slowest").and_then(Value::list).expect("times");
    assert_eq!(slow.len(), 10);
    let name = format!("{}~{}", "é".repeat(187), &sha256(format!("{prefix}54").as_bytes())[..12]);
    assert_eq!(slow[0], Value::List(vec![Value::Text(name), Value::Float(54.0)]));
    assert_eq!(fields.get("failures").and_then(Value::list).expect("failures").len(), 50);
}

#[test]
fn r3_a_file_that_grew_or_whose_parent_became_a_link_is_refused() {
    let p = Project::new();
    fs::create_dir(p.0.join("out")).expect("out");
    p.put("out/one.xml", "<testsuite/>");
    p.put("huge.xml", "<testsuite/>");
    let paths = files::declared(&optional::manifest(&p.0).expect("manifest")).expect("globs");
    let found = files::find(&p.0, &paths, UNIX_EPOCH, &mut Left::default()).expect("reports");
    assert_eq!(found.len(), 2);
    fs::rename(p.0.join("out"), p.0.join("moved")).expect("move");
    symlink("moved", p.0.join("out")).expect("link");
    File::create(p.0.join("huge.xml")).expect("file").set_len(20_000_001).expect("grow");
    for (name, file) in found {
        assert!(file.read(&p.0, &name).is_err());
    }
}

#[test]
fn r3_the_gate_records_checks_and_project_tests_separately_and_respects_activity_off() {
    let p = Project::new();
    let xml = "\u{feff}<?xml version='1.0' encoding='UTF-16'?><testsuite><testcase name='ok'/></testsuite>";
    let bytes: Vec<_> = xml.encode_utf16().flat_map(u16::to_le_bytes).collect();
    fs::write(p.0.join("one.xml"), bytes).expect("report");
    for on in [true, false] {
        if !on {
            p.put(optional::MANIFEST, r#"{"checks":{"test_reports":["*.xml"]},"activity":{"enabled":false}}"#);
        }
        crate::checks_finished(&p.0, 1, 5, "all", false, None);
        assert_eq!(record_tests(&p.0, UNIX_EPOCH).is_some(), on);
        assert_eq!(p.lines().len(), 1);
        let activity = fs::read_to_string(p.0.join(".git/smff/activity.jsonl")).expect("events");
        assert_eq!(activity.lines().count(), 1);
        let fields = json::parse(&activity).expect("event");
        assert_eq!(fields.get("event").and_then(Value::text), Some("checks finished"));
        assert_eq!(fields.get("result").and_then(Value::text), Some("fail"));
        assert_eq!(fields.get("seconds"), Some(&Value::Int(5)));
    }
}

#[test]
fn r6_a_brief_can_only_trust_the_matching_source_and_the_silent_refresh_fires_no_hooks() {
    use crate::{DigestState, digest_state, refresh_digests};
    let project = Project::new();
    let root = &project.0;
    let log = "progress/impl_x.md";
    fs::create_dir(root.join("progress")).expect("progress");
    project.put(optional::MANIFEST, r#"{"context_digest":{"min_source_bytes":0},"hooks":[{"event":"on_run_end"}]}"#);
    project.put(log, "# Logs\n");
    let (state, target) = digest_state(root, log).expect("before");
    assert_eq!(state, DigestState::Missing);
    refresh_digests(root).expect("refresh without the runner");
    assert_eq!(digest_state(root, log).expect("after").0, DigestState::Fresh);
    let doc = fs::read_to_string(root.join(&target)).expect("map");
    project.put(&target, &doc.replace("impl_x", "impl_y"));
    assert_eq!(digest_state(root, log).expect("wrong source").0, DigestState::Stale);
    project.put(&target, &doc);
    project.put(log, "# Next\n");
    assert_eq!(digest_state(root, log).expect("edited").0, DigestState::Stale);
}
