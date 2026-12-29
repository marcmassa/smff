//! Project checks and records shared with the planner.
use super::*;
use base::{
    error::wrong,
    files::LIST,
    json::Value::*,
    text::{from_os, path},
};
use kernel::{
    optional,
    python::str_of,
    safe_fs::{self, Name},
};
use limits::{Pool, SESSION};
use run::{Cache, Prepared, identifier as id};
use stacks::Stacks;
use std::{
    env,
    io::{self, Write},
};
#[path = "quality_files.rs"]
pub(crate) mod files;
use cache::lock;
use files::{discover, manifest};

pub use cache::load as load_cache;

pub fn declared_checks(root: &Path, split: bool) -> Found<Vec<Check>> {
    let m = manifest(root)?;
    let list = match m.get("quality_checks") {
        Some(List(v)) => v.as_slice(),
        None => &[],
        _ => return wrong("quality_checks must be an array"),
    };
    let stacks = stacks::declared(&m)?;
    for item in list {
        if let Some(key) = item.get("stack")
            && !key.text().is_some_and(|s| stacks.contains_key(s))
        {
            let name = str_of(item.get("id").unwrap_or(&Null));
            return wrong(format!("{name}: stack {} is not declared in test_stacks", str_of(key)));
        }
    }
    if split { Ok(list.to_vec()) } else { list.iter().map(|c| run::one_part(c, 1, 1)).collect() }
}

pub(crate) fn warn(s: String) {
    let _ = writeln!(io::stderr(), "{s}");
}

pub fn run_stacks(root: &Path) -> Found<Stacks> {
    let d = stacks::declared(&manifest(root)?)?;
    if !d.is_empty() {
        stacks::sweep(&mut warn, None, None)?
    }
    Stacks::new(root, d)
}

pub(crate) fn proceed() -> Found<()> {
    turns::stopped().map_or(Ok(()), |s| Err(Trouble::Stopped(s)))
}

pub fn save_changes(j: &Judge, cache: &Cache, before: &Cache) -> Found<()> {
    let _guard = lock(j)?;
    let mut latest = load_cache(j)?;
    latest.retain(|k, _| !before.contains_key(k) || cache.contains_key(k));
    for (k, v) in cache {
        if before.get(k) != Some(v) {
            latest.insert(k.clone(), v.clone());
        }
    }
    cache::current(j)?;
    cache::write(j, &latest, true)
}

pub fn save_record(root: &Path, relative: &Path, data: &Value) -> Found<()> {
    let name = Name::new(&from_os(relative.as_os_str()))?;
    if !name.as_str().starts_with(".harness/") {
        return wrong("invalid check record");
    }
    records::write(root, &name, data, true)
}

fn choose(a: &Asked) -> Found<(Vec<Check>, Vec<String>)> {
    let mut checks = a.discovered.clone();
    let mut full = vec![];
    let mut rest = vec![];
    for mut c in declared_checks(&a.declarations, false)? {
        let when = inputs::stages_of(&c)?;
        let has = |s| when.iter().any(|w| w == s);
        if a.stage == Stage::Phase {
            if !has("phase") {
                rest.push(c);
                continue;
            }
            set(&mut c, "required", Bool(true))?;
            checks.push(c)
        } else if has("delivery") {
            checks.push(c)
        } else if has("full") {
            full.push(c)
        } else {
            rest.push(c)
        }
    }
    if a.stage == Stage::Full {
        checks.append(&mut full)
    }
    let mut seen = std::collections::BTreeSet::new();
    for c in checks.iter().chain(&full).chain(&rest) {
        let Some(id) = c.get("id") else { return wrong("'id'") };
        if !id.text().is_some_and(|s| !s.is_empty() && seen.insert(s)) {
            return wrong(format!("check identifiers must be nonempty and unique: {}", str_of(id)));
        }
    }
    let mut notes = vec![];
    if !full.is_empty() {
        let ids = full.iter().map(id).collect::<Found<Vec<_>>>()?.join(", ");
        notes.push(format!("[DEFER] in the full verification (./check.sh --full): {ids}"));
    }
    let always = checks[a.discovered.len()..]
        .iter()
        .filter(|c| matches!(c.get("paths"), None | Some(Null)) && c.get("cache") != Some(&Bool(false)))
        .map(id)
        .collect::<Found<Vec<_>>>()?
        .join(", ");
    if !always.is_empty() {
        notes.push(format!("[NOTE] always run, because they declare no `paths`: {always}"))
    }
    Ok((checks, notes))
}

pub(crate) fn set(check: &mut Check, name: &str, value: Value) -> Found<()> {
    let Dict(fields) = check else { return wrong("invalid check") };
    fields.retain(|(key, _)| key != name);
    fields.push((name.into(), value));
    Ok(())
}

/// How much of a result its caller tells: whether a pass is silent, and the characters of what a failure said. And its turns.
#[derive(Clone, Copy)]
pub(crate) struct Told {
    pub quiet: bool,
    pub shown: usize,
    pub pool: Pool,
}

pub(crate) fn one(
    decides: &dyn Decides,
    j: &Judge,
    a: &Asked,
    stacks: Option<&mut Stacks>,
    c: &Check,
    told: Told,
) -> Found<run::Result> {
    inputs::paths_of(c)?;
    if c.get("command").is_none() {
        return wrong("'command'");
    }
    // Prepare may spend minutes in Git or starting a stack. Give it only this
    // check's pair, never a snapshot that can put back another check's pass.
    let name = id(c)?;
    let base = format!("{name}#base");
    let pair =
        |all: &Cache| [name, &base].into_iter().filter_map(|k| all.get(k).map(|v| (k.to_owned(), v.clone()))).collect::<Cache>();
    let before = {
        let _guard = lock(j)?;
        pair(&load_cache(j)?)
    };
    let mut cache = if a.fresh { Cache::new() } else { before.clone() };
    let options = run::Prepare {
        cache: Some(&mut cache),
        digest: None,
        quiet_pass: told.quiet,
        whole: a.stage == Stage::Full,
        reuse: true,
        stacks,
        report: &mut warn,
        extra: Default::default(),
        decides,
    };
    let (result, selected) = match run::prepare(j, c, options)? {
        Prepared::Ready(ready) => {
            let ran = run::execute(&ready, j.root(), |cmd, t| turns::run(cmd, t, false, told.pool, decides))?;
            (run::finish(&ready, ran, Some(&mut cache), told.quiet, told.shown, a.logs.as_deref(), false)?, false)
        }
        Prepared::Done(result) if !result.succeeded || cache == before => return Ok(result),
        Prepared::Done(result) => (result, true),
    };
    let _guard = lock(j)?;
    let mut latest = cache::latest(j)?;
    // A selector may advance its baseline, but never over a concurrent eviction.
    if !selected || pair(&latest) == before {
        run::forget(&mut latest, name)?;
        latest.extend(cache);
        proceed()?;
        cache::save(j, &latest)?;
    }
    Ok(result)
}

/// After the last check: its stacks end whatever the checks gave, and the record of the passes is left written.
pub(crate) fn close(j: &Judge, stacks: Option<Stacks>, result: Found<bool>) -> Found<bool> {
    let closed = stacks.map_or(Ok(()), |mut s| s.close(&mut warn));
    {
        let _guard = lock(j)?;
        cache::touch(j)?;
    }
    let passed = result?;
    closed.map(|()| passed)
}

/// The end of a gate. A stop, or evidence that is no longer that of the start, goes before its answer.
pub(crate) fn answered(j: &Judge, what: &str, answer: Found<u8>) -> Found<u8> {
    proceed()?;
    cache::current(j)?;
    match answer {
        Err(e) if !matches!(e, Trouble::Stopped(_)) => {
            warn(format!("[FAIL] {what}: {e}"));
            Ok(1)
        }
        answer => answer,
    }
}

/// The options that argparse would take: `--name value`, `--name=value`, a name cut short. A flag gives an empty value.
pub(crate) fn options<'a>(
    args: &'a [String],
    flags: &[&'static str],
    values: &[&'static str],
    mut take: impl FnMut(&'static str, &'a str),
) -> Found<()> {
    let mut words = args.iter().map(String::as_str);
    while let Some(word) = words.next() {
        let (key, inline) = word.split_once('=').map_or((word, None), |(k, v)| (k, Some(v)));
        let all = || flags.iter().chain(values).copied();
        let mut like = all().filter(|s| key.len() > 2 && s.starts_with(key));
        let only = like.next().filter(|_| like.next().is_none());
        match all().find(|s| *s == key).or(only) {
            Some(name) if values.contains(&name) => {
                let value = inline.or_else(|| words.next().filter(|s| !s.starts_with("--")));
                take(name, value.ok_or_else(|| Trouble::Other(format!("{name}: expected one argument")))?);
            }
            Some(name) if inline.is_none() => take(name, ""),
            _ => return wrong(format!("unrecognized arguments: {word}")),
        }
    }
    Ok(())
}

pub(crate) fn sequential(d: &dyn Decides, j: &Judge, a: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
    if a.group.is_some() {
        return wrong("groups need check_plan");
    }
    let (checks, notes) = choose(a)?;
    let mut stacks = run_stacks(j.root())?;
    let result = (|| -> Found<bool> {
        if a.fresh {
            let _guard = lock(j)?;
            cache::save(j, &Cache::new())?;
        }
        let mut passed = a.ready;
        for c in checks {
            let result = one(d, j, a, Some(&mut stacks), &c, Told { quiet: false, shown: 6000, pool: Pool::Checks })?;
            passed &= result.passed;
            let name = id(&c)?.to_owned();
            tell(Outcome::Check { id: name.clone(), name, required: c.get("required") != Some(&Bool(false)), result })?;
        }
        Ok(passed)
    })();
    let passed = close(j, Some(stacks), result)?;
    if a.stage != Stage::Phase && !notes.is_empty() {
        tell(Outcome::Lines(notes))?
    }
    Ok(passed)
}

// A closed pipe must not interrupt the remaining checks or stack cleanup.
#[derive(Default)]
struct Output {
    sent: bool,
    failed: bool,
}

impl Output {
    fn say(&mut self, line: std::fmt::Arguments<'_>) {
        if !self.failed {
            self.failed = writeln!(io::stdout(), "{line}").is_err();
            self.sent |= !self.failed;
        }
    }

    fn tell(&mut self, item: Outcome) -> Found<()> {
        let lines = match item {
            Outcome::Check { result, .. } => result.lines,
            Outcome::Lines(lines) => lines,
        };
        for line in lines {
            self.say(format_args!("{line}"));
        }
        Ok(())
    }

    fn code(&self, passed: bool) -> u8 {
        u8::from(!passed || self.failed && !self.sent)
    }
}

pub(crate) fn launch() -> Launch {
    Launch {
        argv: vec![],
        cwd: None,
        env: env::vars_os().collect(),
        stdin: Stdio::inherit(),
        stdout: Stdio::inherit(),
        stderr: Stdio::inherit(),
    }
}

fn project(args: &[String], mode: &str, j: &Judge, mut a: Asked, planner: Planner) -> Found<u8> {
    let root = j.root();
    let mut output = Output::default();
    if mode == "spec" && a.group.is_none() {
        output.say(format_args!("[SKIP] project-checks (optional): --spec-only selected"));
        return Ok(output.code(true));
    }
    let read = || files::read(root, optional::MANIFEST);
    let initial = read()?;
    let simple = Simple { worktree: root, planner };
    files::read(root, optional::CATALOGUE)?;
    let plan = (!optional::settings_on(root, "pace", root)?.is_empty()).then(|| planner(root));
    if let Some(d) = &plan {
        let valid = optional::gate(root, "pace", "check_plan").and_then(|_| d.wrong(&declared_checks(root, true)?));
        if let Some(why) = valid.unwrap_or_else(|e| Some(e.to_string())) {
            writeln!(io::stderr(), "[FAIL] check plan: {why}")?;
            return Ok(1);
        }
        if !turns::within(env::var_os(SESSION).as_deref())? {
            let mut cmd = launch();
            cmd.argv = vec![env::current_exe()?.into_os_string(), "project-checks".into()];
            cmd.argv.extend(args.iter().map(|s| path(s).into_os_string()));
            return turns::run(cmd, None, true, Pool::Checks, &**d).map(|c| c as u8);
        }
    } else if let Some(group) = &a.group {
        writeln!(io::stderr(), "[FAIL] group {group}: only a project with `check_plan` in .agents/agentic.json has groups")?;
        return Ok(1);
    }
    if a.group.is_none() {
        (a.ready, a.discovered) = discover(root, mode, &mut output)?
    }
    if initial != read()? {
        return wrong(".agents/agentic.json changed during discovery");
    }
    let _ = rustix::process::nice(10);
    let notes = if plan.is_some() && a.group.is_none() { choose(&a)?.1 } else { vec![] };
    let passed = plan.as_deref().unwrap_or(&simple).run(j, &a, &mut |item| output.tell(item))?;
    output.tell(Outcome::Lines(notes))?;
    Ok(output.code(passed))
}

pub(crate) fn main(args: &[String], running: Option<&str>, planner: Planner) -> Found<u8> {
    turns::listen()?;
    let mut mode = "all";
    let mut a = Asked::new(PathBuf::new(), Stage::Delivery);
    options(args, &["--full", "--fresh"], &["--root", "--mode", "--group", "--log-dir"], |name, value| match name {
        "--root" => a.declarations = path(value),
        "--mode" => mode = value,
        "--group" => a.group = Some(value.into()),
        "--log-dir" => a.logs = Some(path(value)),
        "--full" => a.stage = Stage::Full,
        _ => a.fresh = true,
    })?;
    if !matches!(mode, "all" | "py" | "ts" | "go" | "spec") {
        return wrong(format!("invalid --mode: {mode}"));
    }
    if a.declarations.as_os_str().is_empty() {
        return wrong("--root is required");
    }
    a.declarations = a.declarations.canonicalize()?;
    let j = judge::of(&a.declarations, running.unwrap_or_default())?;
    answered(&j, "project-checks (required)", project(args, mode, &j, a, planner))
}
