//! Count cases, not a tool's summary attributes. Nested suites belong to their outer suite.
//! A document builds a private set of counts until its closing tag has been checked.
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;
use std::time::Instant;

use base::chars::{is_printable, is_word};
use base::digest::sha256;
use base::json::Value;
use base::text::{cut, squeezed};
use kernel::events::Kind;

use super::xml::{self, Attributes};
use super::{MOST, TOO_MANY};

pub(super) type Suites = BTreeMap<String, Suite>;

pub(super) struct Names {
    roots: Vec<String>,
    home: Option<String>,
}

impl Names {
    pub fn new(given: &Path, real: &Path) -> Self {
        let mut roots: Vec<_> = [given, real]
            .into_iter()
            .filter_map(Path::to_str)
            .map(|s| s.trim_end_matches('/'))
            .filter(|s| !s.is_empty())
            .map(str::to_owned)
            .collect();
        roots.sort_by_key(|s| std::cmp::Reverse(s.len()));
        roots.dedup();
        let home = std::env::home_dir().and_then(|p| p.into_os_string().into_string().ok()).filter(|s| s.len() > 1);
        Self { roots, home }
    }

    fn clean(&self, raw: &str) -> String {
        let mut text = raw.to_owned();
        for path in &self.roots {
            text = without(&text, path, false);
        }
        if let Some(home) = &self.home {
            text = without(&text, home, true);
        }
        let text = squeezed(&text.chars().map(|c| if is_printable(c) { c } else { ' ' }).collect::<String>());
        if text.chars().count() > 200 { format!("{}~{}", cut(&text, 187), &sha256(text.as_bytes())[..12]) } else { text }
    }

    fn suite(&self, raw: &str) -> String {
        let text = self.clean(raw);
        if text.starts_with('/')
            && !text.contains(' ')
            && let Some((_, name)) = text.rsplit_once('/')
        {
            return name.into();
        }
        text
    }
}

// A path below home but outside this project keeps only its last name. A similar folder name is not a match.
fn without(mut rest: &str, path: &str, home: bool) -> String {
    let mut out = String::new();
    while let Some((before, after)) = rest.split_once(path) {
        out.push_str(before);
        rest = after;
        if let Some(below) = rest.strip_prefix('/') {
            rest = below;
            if home {
                let part = below.split(|c: char| c.is_whitespace() || c == ':').next().unwrap_or_default();
                if let Some(at) = part.rfind('/') {
                    rest = &below[at + 1..];
                }
            }
        } else if rest.starts_with(|c| is_word(c) || c == '-' || c == '.') {
            out.push_str(path);
        }
    }
    out.push_str(rest);
    out
}

fn seconds(raw: &str) -> Option<f64> {
    let (number, exponent) = raw.split_once(['e', 'E']).map_or((raw, None), |(n, e)| (n, Some(e)));
    if !(1..=40).contains(&number.len()) || !number.bytes().all(|c| c.is_ascii_digit() || c == b'.' || c == b',') {
        return None;
    }
    if let Some(e) = exponent {
        let digits = e.strip_prefix(['+', '-']).unwrap_or(e);
        if !(1..=3).contains(&digits.len()) || !digits.bytes().all(|c| c.is_ascii_digit()) {
            return None;
        }
    }
    let time = if number.contains('.') { raw.replace(',', "").parse().ok()? } else { raw.parse().ok()? };
    Kind::Seconds.holds(&Value::Float(time)).then_some(time)
}

#[derive(Default)]
struct Case {
    depth: usize,
    name: String,
    time: Option<f64>,
    failure: bool,
    error: bool,
    skipped: bool,
}

#[derive(Default)]
pub(super) struct Suite {
    tests: i64,
    pub failed: i64,
    skipped: i64,
    pub seconds: f64,
    slowest: Vec<(String, f64)>,
    failures: BTreeSet<String>,
}

impl Suite {
    fn add(&mut self, case: Case) {
        self.tests += 1;
        self.seconds += case.time.unwrap_or_default();
        if let Some(time) = case.time
            && !case.skipped
        {
            self.slowest.push((case.name.clone(), time));
        }
        if case.error || case.failure {
            self.failed += 1;
            self.failures.insert(case.name);
        } else if case.skipped {
            self.skipped += 1;
        }
        self.trim();
    }

    pub fn join(&mut self, other: Self) {
        self.tests += other.tests;
        self.failed += other.failed;
        self.skipped += other.skipped;
        self.seconds += other.seconds;
        self.slowest.extend(other.slowest);
        self.failures.extend(other.failures);
        self.trim();
    }

    fn trim(&mut self) {
        self.slowest.sort_unstable_by(|a, b| b.1.total_cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
        self.slowest.truncate(10);
        while self.failures.len() > 50 {
            self.failures.pop_last();
        }
    }

    pub fn fields(self, name: String, tree: &Value) -> Vec<(String, Value)> {
        let rounded = |s: f64| Value::Float((s * 1000.0).round_ties_even() / 1000.0);
        let slowest = self.slowest.into_iter().map(|(name, time)| Value::List(vec![Value::Text(name), rounded(time)]));
        vec![
            ("suite".into(), Value::Text(name)),
            ("tree".into(), tree.clone()),
            ("tests".into(), Value::Int(self.tests)),
            ("failed".into(), Value::Int(self.failed)),
            ("skipped".into(), Value::Int(self.skipped)),
            ("seconds".into(), rounded(self.seconds)),
            ("slowest".into(), Value::List(slowest.collect())),
            ("failures".into(), Value::List(self.failures.into_iter().map(Value::Text).collect())),
        ]
    }
}

struct Outer {
    depth: usize,
    name: String,
    time: Option<f64>,
}

pub(super) struct Report<'a> {
    names: &'a Names,
    title: String,
    suites: Suites,
    outer: Option<Outer>,
    totals: Suite,
    loose: Suite,
    case: Option<Case>,
    last: Option<Case>,
}

impl Report<'_> {
    pub fn start(&mut self, tag: &str, attrs: &Attributes<'_>, depth: usize) {
        if let Some(case) = &mut self.case {
            if depth == case.depth + 1 {
                match tag {
                    "failure" => case.failure = true,
                    "error" => case.error = true,
                    "skipped" => case.skipped = true,
                    _ => {}
                }
            }
            return;
        }
        match tag {
            "testsuites" => {
                let name = self.names.suite(&attrs.name);
                if !name.is_empty() {
                    self.title = name;
                }
            }
            "testsuite" if self.outer.is_none() => {
                self.settle();
                let mut name = self.names.suite(&attrs.name);
                if name.is_empty() {
                    name.clone_from(&self.title);
                }
                self.outer = Some(Outer { depth, name, time: seconds(&attrs.time) });
            }
            "testcase" => {
                let mut name = self.names.clean(&attrs.name);
                let class = self.names.suite(&attrs.class);
                if !class.is_empty() && !name.starts_with(&class) && self.outer.as_ref().is_none_or(|s| s.name != class) {
                    name = if name.is_empty() { class } else { self.names.clean(&format!("{class}::{name}")) };
                }
                if name.is_empty() {
                    name = "unnamed".into();
                }
                self.case = Some(Case {
                    depth,
                    name,
                    time: seconds(&attrs.time),
                    skipped: matches!(attrs.status.as_ref(), "notrun" | "disabled" | "skipped"),
                    ..Case::default()
                });
            }
            _ => {}
        }
    }

    pub fn end(&mut self, depth: usize) -> Result<(), &'static str> {
        if self.case.as_ref().is_some_and(|case| case.depth == depth)
            && let Some(case) = self.case.take()
        {
            // pytest can put a teardown error in an adjacent case with the same name.
            if let Some(last) = &mut self.last
                && case.name == last.name
                && case.error
                && !case.failure
                && !case.skipped
            {
                last.error = true;
            } else {
                self.settle();
                self.last = Some(case);
            }
        }
        if self.outer.as_ref().is_some_and(|suite| suite.depth == depth) {
            self.settle();
            if let Some(suite) = self.outer.take() {
                let mut counts = std::mem::take(&mut self.totals);
                if let Some(time) = suite.time {
                    counts.seconds = time;
                }
                self.close(suite.name, counts)?;
            }
        }
        Ok(())
    }

    fn settle(&mut self) {
        if let Some(last) = self.last.take() {
            if self.outer.is_some() {
                self.totals.add(last);
            } else {
                self.loose.add(last);
            }
        }
    }

    fn close(&mut self, name: String, suite: Suite) -> Result<(), &'static str> {
        if suite.tests > 0 {
            self.suites.entry(name).or_default().join(suite);
        }
        if self.suites.len() > MOST { Err(TOO_MANY) } else { Ok(()) }
    }
}

pub(super) fn read(bytes: &[u8], title: &str, names: &Names, until: Instant) -> Result<Suites, &'static str> {
    let title = names.suite(title);
    let mut report = Report {
        names,
        title: if title.is_empty() { "unnamed".into() } else { title },
        suites: Suites::new(),
        outer: None,
        totals: Suite::default(),
        loose: Suite::default(),
        case: None,
        last: None,
    };
    xml::read(bytes, until, &mut report)?;
    report.settle();
    let loose = std::mem::take(&mut report.loose);
    let title = std::mem::take(&mut report.title);
    report.close(title, loose)?;
    Ok(report.suites)
}
