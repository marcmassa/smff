//! The planner owns selection, stacks, publication and reporting. Only execute runs in a worker.
use std::env;
use std::fs::{File, TryLockError};
use std::io::{self, Write};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::Path;
use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread::{self, ScopedJoinHandle};
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use checks::run::{self, Cache, Environment, Prepare, Prepared, Ran, Ready, Result};
use checks::{Asked, Judge, Outcome, Stage, cache, limits, quality, stacks::Stacks, turns};
use kernel::safe_fs::{self, Name};

use crate::groups::{Groups, Stats};
use crate::plan::{self, Ended, Item, Plan, Status};

const TIMES: &str = ".harness/check-times.json";

fn warn(line: String) {
    let _ = writeln!(io::stderr(), "{line}");
}

// Same flock as checks::cache. Keep the read, comparison and replacement together, never selection or execution.
fn lock(judge: &Judge) -> Found<File> {
    let file = File::options().read(true).open(judge.root())?;
    let start = Instant::now();
    loop {
        turns::proceed()?;
        match file.try_lock() {
            Ok(()) => return Ok(file),
            Err(TryLockError::Error(e)) => return Err(e.into()),
            Err(_) if start.elapsed().as_secs() >= 120 => return wrong("check-cache.json lock timeout"),
            Err(_) => thread::sleep(Duration::from_millis(10)),
        }
    }
}

// A broken estimate costs only scheduling information. It never grants a pass.
fn times(root: &Path) -> Value {
    let read = || safe_fs::read(root, &Name::new(TIMES)?, Some(LIST));
    match read().ok().flatten().and_then(|b| parse_bytes(&b)) {
        Some(data @ Value::Dict(_)) => data,
        _ => Value::Dict(vec![]),
    }
}

fn record(root: &Path, name: &str, seconds: f64, mib: Option<u64>) -> Found<()> {
    let Value::Dict(mut all) = times(root) else { unreachable!() };
    let mut entry = vec![];
    if let Some(i) = all.iter().position(|(key, _)| key == name)
        && let (_, Value::Dict(old)) = all.swap_remove(i)
    {
        entry = old;
    }
    entry.retain(|(k, _)| k != "seconds" && (k != "mib" || mib.is_none()));
    entry.push(("seconds".into(), Value::Float((seconds * 1000.).round_ties_even() / 1000.)));
    if let Some(peak) = mib {
        entry.push(("mib".into(), Value::Int(peak as i64)));
    }
    all.push((name.into(), Value::Dict(entry)));
    quality::save_record(root, Path::new(TIMES), &Value::Dict(all))
}

fn pair(disk: &Cache, name: &str) -> Cache {
    [name, &format!("{name}#base")].into_iter().filter_map(|k| disk.get(k).map(|v| (k.to_owned(), v.clone()))).collect()
}

fn share(item: &Item, limit: u64) -> Environment {
    let cores = item.cores.min(limit).to_string();
    let mut extra = Environment::from([("HARNESS_CHECK_CORES_SHARE".into(), cores.clone().into())]);
    if item.check.get("cores").is_some() {
        for key in ["CARGO_BUILD_JOBS", "RUST_TEST_THREADS"] {
            extra.insert(key.into(), cores.clone().into());
        }
    }
    extra
}

struct Clock {
    start: Instant,
    last: [Option<Instant>; 2],
    sum: f64,
}

impl Clock {
    fn totals(&self, plan: &Plan) -> String {
        let mut stages = format!("{:.1} s in total", self.start.elapsed().as_secs_f64());
        let mut since = self.start;
        for (i, label) in ["light", "heavy"].into_iter().enumerate() {
            if let Some(end) = self.last[i] {
                stages.push_str(&format!(", {label} stage {:.1} s", (end - since).as_secs_f64()));
                since = end;
            } else if plan.items.iter().any(|item| !item.name.is_empty() && usize::from(item.heavy) == i) {
                stages.push_str(&format!(", {label} stage not run"));
            }
        }
        let wait = env::var(limits::WAITED).ok().and_then(|s| s.trim().parse::<f64>().ok());
        let waited = match wait {
            Some(s) if s.is_finite() && s >= 0. => format!("before them, {s:.1} s waiting for the turn on the machine"),
            _ => "the wait for the turn on the machine is not known".into(),
        };
        format!("[INFO] time of the checks: {stages}; {waited}; one after another they add up to {:.1} s", self.sum)
    }
}

fn broken(item: &Item, error: Trouble, mut lines: Vec<String>) -> Found<Result> {
    let kind = match error {
        Trouble::Stopped(_) => return Err(error),
        Trouble::Missing(_) => "FileNotFoundError",
        _ if error.said().starts_with("[Errno 8]") => "OSError",
        _ if error.said().starts_with("[Errno 13]") => "PermissionError",
        _ => "ValueError",
    };
    let label = if item.required { "required" } else { "optional" };
    lines.push(format!("[FAIL] {} ({label}): {kind}: {error}", item.name));
    Ok(Result { passed: !item.required, succeeded: false, seconds: 0., lines })
}

struct Run<'a> {
    judge: &'a Judge,
    asked: &'a Asked,
    limit: u64,
    ended: Ended,
    valid: bool,
    clock: Clock,
    tell: &'a mut dyn FnMut(Outcome) -> Found<()>,
}

impl Run<'_> {
    fn say(&mut self, item: &Item, result: Result, status: Status) -> Found<()> {
        self.ended.insert(item.name.clone(), status);
        (self.tell)(Outcome::Check { id: item.id.clone(), name: item.name.clone(), required: item.required, result })
    }

    fn keep(&mut self, item: &Item, result: Result, kept: Cache, selected: Option<Cache>, measured: Option<Stats>) -> Found<()> {
        // Plan::passed judges dependencies and required checks. A failure of
        // the gate itself matters even while running an optional check.
        self.valid &= result.passed;
        self.clock.last[usize::from(item.heavy)] = Some(Instant::now());
        self.clock.sum += result.seconds;
        {
            let _guard = lock(self.judge)?;
            let mut disk = cache::load(self.judge)?;
            // A full failure invalidates even a pass published since dispatch.
            // A hit never writes back its snapshot. Advance a selector's base
            // only if nobody invalidated it during selection.
            if self.asked.stage == Stage::Full && !result.succeeded {
                run::forget(&mut disk, &item.name)?;
            } else if result.succeeded
                && !kept.is_empty()
                && selected.is_none_or(|old| kept != old && pair(&disk, &item.name) == old)
            {
                run::forget(&mut disk, &item.name)?;
                disk.extend(kept);
            }
            turns::proceed()?;
            cache::save(self.judge, &disk)?;
            if let Some(stats) = measured
                && let Err(e) = record(self.judge.root(), &item.name, result.seconds, stats.mib)
            {
                warn(format!("[WARN] could not save {TIMES}: {e}"));
            }
        }
        let status = if result.succeeded { Status::Passed } else { Status::Failed };
        self.say(item, result, status)
    }

    fn start(&mut self, item: &Item, stacks: &mut Stacks) -> Found<Option<Ready>> {
        let old = {
            let _guard = lock(self.judge)?;
            pair(&cache::load(self.judge)?, &item.name)
        };
        let mut kept = if self.asked.fresh { Cache::new() } else { old.clone() };
        let whole = self.asked.stage == Stage::Full;
        let mut warnings = vec![];
        let planner = crate::planner(self.judge.root());
        let options = Prepare {
            cache: Some(&mut kept),
            digest: None,
            quiet_pass: false,
            whole,
            reuse: !whole,
            stacks: Some(stacks),
            report: &mut |s| warnings.push(s),
            extra: share(item, self.limit),
            decides: &*planner,
        };
        let result = match crate::prepare(self.judge, &item.check, options) {
            Ok(Prepared::Ready(mut ready)) => {
                ready.lines.extend(warnings);
                return Ok(Some(ready));
            }
            Ok(Prepared::Done(mut result)) => {
                result.lines.extend(warnings);
                result
            }
            Err(error) => broken(item, error, warnings)?,
        };
        self.keep(item, result, kept, Some(old), None)?;
        Ok(None)
    }

    fn end(&mut self, item: &Item, ready: Ready, answer: Found<Ran>, stats: Stats) -> Found<()> {
        let mut kept = Cache::new();
        let measured = answer.is_ok().then_some(stats);
        let finished =
            answer.and_then(|ran| run::finish(&ready, ran, Some(&mut kept), false, 6000, self.asked.logs.as_deref(), true));
        let mut result = match finished {
            Ok(result) => result,
            Err(error) => broken(item, error, ready.lines)?,
        };
        result.passed &= !stats.supervision_failed;
        if stats.left != 0
            && result.succeeded
            && let Some(line) = result.lines.last_mut()
        {
            let plural = if stats.left == 1 { "" } else { "es" };
            line.push_str(&format!("; it left {} process{plural} behind, stopped", stats.left));
        }
        self.keep(item, result, kept, None, measured)
    }

    fn follow(&mut self, plan: &Plan, groups: &Groups, stacks: &mut Stacks) -> Found<bool> {
        let root = self.judge.root();
        thread::scope(|scope| {
            let (send, receive) = mpsc::channel();
            // Python reports unfinished checks in dispatch order, including
            // the reordering of checks that start a stack.
            let mut active: Vec<(&str, Worker<'_>)> = Vec::new();
            let mut lines = vec![];
            let unkept = |name: &str| format!("[INFO] {name} ended well, pass not kept");
            let outcome = catch_unwind(AssertUnwindSafe(|| {
                while self.ended.len() < plan.items.len() {
                    turns::proceed()?;
                    let running = active.iter().map(|&(name, _)| name.to_owned()).collect();
                    let mut step = plan.step(&running, &self.ended);
                    if step.not_run.is_empty() && step.start.is_empty() && active.is_empty() {
                        return wrong("check plan has no next step");
                    }
                    for (item, line) in step.not_run {
                        let result = Result { passed: !item.required, succeeded: false, seconds: 0., lines: vec![line] };
                        self.say(item, result, Status::NotRun)?;
                    }
                    step.start.sort_by_key(|item| item.check.get("stack").is_some_and(Value::is_true));
                    for item in step.start {
                        turns::proceed()?;
                        let Some(ready) = self.start(item, stacks)? else { continue };
                        let done = send.clone();
                        let worker = thread::Builder::new().spawn_scoped(scope, move || {
                            let answer = run::execute(&ready, root, |cmd, time| groups.run(&item.name, cmd, time));
                            let _ = done.send(item);
                            (ready, answer)
                        })?;
                        active.push((&item.name, worker));
                    }
                    if !active.is_empty() {
                        let item = next(&receive, &active)?;
                        turns::proceed()?;
                        let at = active
                            .iter()
                            .position(|&(name, _)| name == item.name)
                            .ok_or_else(|| Trouble::Other("unexpected check result".into()))?;
                        let (_, worker) = active.remove(at);
                        let (ready, answer) = worker.join().map_err(|_| Trouble::Other("check worker panicked".into()))?;
                        let success = answer.as_ref().is_ok_and(|ran| ran.code == 0);
                        if let Err(error) = self.end(item, ready, answer, groups.stats(&item.name)) {
                            // A stop can land between the join and the save. Once
                            // say has started, publication has already finished.
                            if success && !self.ended.contains_key(&item.name) {
                                lines.push(unkept(&item.name));
                            }
                            return Err(error);
                        }
                    }
                }
                Ok(plan.passed(&self.ended) && self.valid)
            }))
            .unwrap_or_else(|_| wrong("check planner panicked"));
            if outcome.is_err() {
                groups.cancel();
            }
            let mut unfinished = vec![];
            for (name, worker) in active {
                if matches!(worker.join(), Ok((_, Ok(ran))) if ran.code == 0) {
                    lines.push(unkept(name));
                } else {
                    unfinished.push(name);
                }
            }
            if !unfinished.is_empty() {
                lines.push(format!("[INFO] stopped before they ended: {}", unfinished.join(", ")));
            }
            if turns::stopped().is_some() && !lines.is_empty() {
                // A failed reporter must not interrupt stack cleanup or mask the signal.
                let _ = catch_unwind(AssertUnwindSafe(|| (self.tell)(Outcome::Lines(lines))));
            }
            outcome
        })
    }
}

type Worker<'s> = ScopedJoinHandle<'s, (Ready, Found<Ran>)>;

// The planner retains a sender for future steps. A worker that panicked or dropped
// its sender therefore needs an independent check, followed by a final queue read.
fn next<'a>(receive: &mpsc::Receiver<&'a Item>, active: &[(&str, Worker<'_>)]) -> Found<&'a Item> {
    loop {
        turns::proceed()?;
        match receive.recv_timeout(Duration::from_millis(50)) {
            Ok(item) => return Ok(item),
            Err(RecvTimeoutError::Timeout) if !active.iter().any(|(_, worker)| worker.is_finished()) => (),
            _ => return receive.try_recv().map_err(|_| Trouble::Other("check worker closed without a result".into())),
        }
    }
}

/// Deliver each result in completion order after saving it. The caller owns the turn.
pub fn run(judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
    let checks = crate::work::declared(asked)?;
    let (memory, limit) = turns::budgets()?;
    let cores = if env::var("HARNESS_CHECK_SERIAL").as_deref() == Ok("1") { 1 } else { limit };
    let mut plan =
        match plan::plan(&checks, &times(judge.root()), cores, memory, asked.stage, asked.group.as_deref(), &asked.discovered) {
            Ok(plan) => plan,
            Err(e) => {
                warn(format!("[FAIL] check plan: {e}"));
                return Ok(false);
            }
        };
    if asked.fresh && !plan.items.is_empty() {
        let _guard = lock(judge)?;
        let mut disk = cache::load(judge)?;
        if asked.group.is_some() {
            for item in &plan.items {
                run::forget(&mut disk, &item.name)?;
            }
        } else {
            disk.clear();
        }
        cache::save(judge, &disk)?;
    }
    let mut ended = Ended::new();
    if !asked.ready {
        // A failed discovery is a required light prerequisite with no project name.
        plan.items.insert(
            0,
            Item {
                id: String::new(),
                name: String::new(),
                check: Value::Null,
                heavy: false,
                required: true,
                cores: 0,
                memory: 0.,
                uses: vec![],
                needs: vec![],
                seconds: None,
                discovered: false,
            },
        );
        ended.insert(String::new(), Status::Failed);
    }
    let mut stacks = quality::run_stacks(judge.root())?;
    let clock = Clock { start: Instant::now(), last: [None; 2], sum: 0. };
    let mut run = Run { judge, asked, limit, ended, valid: true, clock, tell };
    let groups = Groups::enter(&mut stacks)?;
    let outcome = run.follow(&plan, &groups, &mut stacks);
    let closed = groups.finish(&mut stacks, &mut warn);
    if let Err(stop) = turns::proceed() {
        if let Err(error) = &outcome
            && !matches!(error, Trouble::Stopped(_))
        {
            warn(format!("[FAIL] check plan: {}", error.why()));
        }
        return Err(stop);
    }
    let passed = outcome?;
    closed?;
    (run.tell)(Outcome::Lines(vec![run.clock.totals(&plan)]))?;
    Ok(passed)
}
