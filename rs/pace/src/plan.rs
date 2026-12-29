//! Pure decisions for check_pace and check_work. No cache, process or clock.
use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};

use base::error::{Found, wrong as refuse};
use base::json::Value;
use checks::{Check, Stage};

mod validate;
use validate::{scoped, stages, validate};

/// A bad plan gives its first diagnostic, a valid one gives None.
pub fn wrong(checks: &[Check]) -> Found<Option<String>> {
    Ok(validate(checks).err().map(|error| error.to_string()))
}

fn words(run: Stage) -> &'static str {
    match run {
        Stage::Phase => "the end of a phase",
        Stage::Delivery => "the delivery",
        Stage::Full => "the full verification",
    }
}

// Accessors below operate on validated checks, or checks supplied by discovery.
fn id(check: &Check) -> &str {
    check.get("id").and_then(Value::text).unwrap_or_default()
}

fn strings<'a>(check: &'a Check, key: &str) -> Vec<&'a str> {
    check.get(key).and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text).collect()
}

pub fn is_heavy(check: &Check) -> Found<bool> {
    if let Some(heavy) = check.get("heavy") {
        return Ok(heavy.is_true());
    }
    Ok(check.get("stack").is_some_and(Value::is_true) || stages(check)?.iter().all(|s| *s == "full"))
}

pub fn in_run(check: &Check, run: Stage) -> Found<bool> {
    let when = stages(check)?;
    let delivery = when.contains(&"delivery");
    Ok(match run {
        Stage::Phase => when.contains(&"phase") || delivery && scoped(check)? && !is_heavy(check)?,
        Stage::Delivery => delivery,
        Stage::Full => delivery || when.contains(&"full"),
    })
}

pub fn names_of(check: &Check) -> Vec<String> {
    match check.get("parts") {
        Some(Value::Int(parts @ 2..=16)) => (1..=*parts).map(|p| format!("{} {p}/{parts}", id(check))).collect(),
        _ => vec![id(check).into()],
    }
}

fn one_part(check: &Check, name: &str, part: usize, parts: usize) -> Check {
    if parts == 1 {
        return check.clone();
    }
    let mut fields = Vec::new();
    for (key, value) in check.dict().unwrap_or_default() {
        let field = match key.as_str() {
            "parts" => continue,
            "id" => Value::Text(name.into()),
            "command" => Value::List(
                strings(check, key)
                    .into_iter()
                    .map(|s| Value::Text(s.replace("{parts}", &parts.to_string()).replace("{part}", &part.to_string())))
                    .collect(),
            ),
            _ => value.clone(),
        };
        fields.push((key.clone(), field));
    }
    Value::Dict(fields)
}

fn of_group(checks: &[Check], chosen: &mut Vec<&Check>, group: &str, run: Stage) -> Found<()> {
    let includes = |check: &Check| check.get("group").and_then(Value::text) == Some(group);
    if !checks.iter().any(includes) {
        return refuse(format!("group {group}: no check says it"));
    }
    let by_id: HashMap<_, _> = chosen.iter().map(|&c| (id(c), c)).collect();
    let mut pending: Vec<_> = chosen.iter().copied().filter(|c| includes(c)).collect();
    if pending.is_empty() {
        return refuse(format!("group {group}: none of its checks is part of {}", words(run)));
    }
    let mut wanted = HashSet::new();
    while let Some(check) = pending.pop() {
        if wanted.insert(id(check)) {
            pending.extend(strings(check, "needs").into_iter().map(|name| by_id[name]));
        }
    }
    chosen.retain(|check| wanted.contains(id(check)));
    Ok(())
}

#[derive(Debug)]
pub struct Item {
    /// Declaration id, even when the runnable check has a part name.
    pub id: String,
    pub name: String,
    pub check: Check,
    pub heavy: bool,
    pub required: bool,
    pub cores: u64,
    pub memory: f64,
    pub uses: Vec<String>,
    pub needs: Vec<String>,
    /// Keep a recorded integer exact, even when it would round to the next time as f64.
    pub seconds: Option<Value>,
    // A private resource. No string in a project's uses can conflict with it.
    pub discovered: bool,
}

#[derive(Debug)]
pub struct Plan {
    pub items: Vec<Item>,
    pub cores: u64,
    pub memory: u64,
}

fn known<'a>(entry: Option<&'a Value>, key: &str) -> Option<&'a Value> {
    let value = entry?.get(key)?;
    match value {
        Value::Int(n) if *n > 0 => Some(value),
        Value::Big(s) if !s.starts_with('-') => Some(value),
        Value::Float(x) if *x > 0.0 && x.is_finite() => Some(value),
        _ => None,
    }
}

fn amount(value: &Value) -> f64 {
    match value {
        Value::Int(n) => *n as f64,
        Value::Big(s) => s.parse().unwrap_or(f64::INFINITY),
        Value::Float(x) => *x,
        _ => 0.0,
    }
}

fn duration_order(a: &Item, b: &Item) -> Ordering {
    let (a, b) = (a.seconds.as_ref(), b.seconds.as_ref());
    let (x, y) = (a.map_or(0.0, amount), b.map_or(0.0, amount));
    // At and above 2^53 even a float has no fractional part. Resolve a
    // rounded tie by comparing exact positive integer lengths and digits.
    fn digits(value: Option<&Value>) -> String {
        match value {
            Some(Value::Big(s)) => s.clone(),
            Some(Value::Int(n)) => n.to_string(),
            Some(Value::Float(x)) => format!("{x:.0}"),
            _ => String::new(),
        }
    }
    if x == y && x >= (1_u64 << 53) as f64 {
        let (left, right) = (digits(a), digits(b));
        left.len().cmp(&right.len()).then_with(|| left.cmp(&right))
    } else {
        x.total_cmp(&y)
    }
}

/// Split after grouping and expand every need to *all* its parts. A check over
/// the machine's budget is legal: step will run it on an otherwise idle machine.
pub fn plan(
    checks: &[Check],
    times: &Value,
    cores: u64,
    memory: u64,
    run: Stage,
    group: Option<&str>,
    discovered: &[Check],
) -> Found<Plan> {
    validate(checks)?;
    let mut chosen = vec![];
    for check in checks {
        if in_run(check, run)? {
            chosen.push(check);
        }
    }
    if let Some(group) = group {
        of_group(checks, &mut chosen, group, run)?;
    }
    let mut items = vec![];
    let mut add = |original: &Check, check: Check, heavy, uses, needs, discovered| {
        let name = id(&check).to_owned();
        let entry = times.get(&name);
        let required = check.get("required").is_none_or(Value::is_true);
        let share = match check.get("cores") {
            Some(Value::Int(n)) => *n as u64,
            _ => 1,
        };
        items.push(Item {
            id: id(original).into(),
            name,
            check,
            heavy,
            required,
            cores: share,
            memory: known(entry, "mib").map_or(memory as f64 / 4.0, amount),
            uses,
            needs,
            seconds: known(entry, "seconds").cloned(),
            discovered,
        });
    };
    if group.is_none() && !discovered.is_empty() {
        let mut taken: HashSet<_> = checks.iter().flat_map(names_of).collect();
        taken.extend(checks.iter().map(|c| id(c).to_owned()));
        for check in discovered {
            if !taken.insert(id(check).into()) {
                return refuse(format!("{}: SMFF discovers a check with the same id", id(check)));
            }
            add(check, check.clone(), false, vec![], vec![], true);
        }
    }
    let names: HashMap<_, _> = chosen.iter().map(|c| (id(c), names_of(c))).collect();
    for check in chosen {
        let needs: Vec<_> = strings(check, "needs").into_iter().flat_map(|need| names[need].iter().cloned()).collect();
        let parts = &names[id(check)];
        for (i, name) in parts.iter().enumerate() {
            let one = one_part(check, name, i + 1, parts.len());
            let uses = strings(check, "uses").into_iter().map(String::from).collect();
            add(check, one, is_heavy(check)?, uses, needs.clone(), false);
        }
    }
    items.sort_by(|a, b| a.heavy.cmp(&b.heavy).then_with(|| duration_order(b, a)));
    Ok(Plan { items, cores, memory })
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Status {
    Passed,
    Failed,
    NotRun,
}

pub type Ended = HashMap<String, Status>;

#[derive(Debug, Default)]
pub struct Step<'a> {
    pub start: Vec<&'a Item>,
    pub not_run: Vec<(&'a Item, String)>,
}

fn passed(items: &[Item], ended: &Ended) -> bool {
    items.iter().all(|item| !item.required || ended.get(&item.name) == Some(&Status::Passed))
}

fn leave_out<'a>(items: &'a [Item], ended: &mut Ended, step: &mut Step<'a>) {
    // Repeat in plan order: a dependent can precede its failed prerequisite.
    loop {
        let before = step.not_run.len();
        for item in items {
            if !ended.contains_key(&item.name)
                && let Some(need) = item.needs.iter().find(|&n| ended.get(n).is_some_and(|s| *s != Status::Passed))
            {
                ended.insert(item.name.clone(), Status::NotRun);
                let (mark, label) = if item.required { ("FAIL", "required") } else { ("SKIP", "optional") };
                step.not_run.push((item, format!("[{mark}] {} ({label}): not run, it needs {need}", item.name)));
            }
        }
        if before == step.not_run.len() {
            return;
        }
    }
}

impl Plan {
    pub fn passed(&self, ended: &Ended) -> bool {
        passed(&self.items, ended)
    }

    fn fits(&self, item: &Item, active: &[&Item]) -> bool {
        if active.is_empty() {
            return true;
        }
        if active.iter().any(|a| a.discovered && item.discovered || item.uses.iter().any(|u| a.uses.contains(u))) {
            return false;
        }
        active.iter().map(|a| a.cores).sum::<u64>() + item.cores <= self.cores
            && active.iter().map(|a| a.memory).sum::<f64>() + item.memory <= self.memory as f64
    }

    /// The caller records NotRun for each exclusion and starts all returned items.
    pub fn step(&self, running: &HashSet<String>, ended: &Ended) -> Step<'_> {
        let mut result = Step::default();
        let mut ended = ended.clone();
        let (light, heavy) = self.items.split_at(self.items.partition_point(|item| !item.heavy));
        let mut stage = light;
        leave_out(light, &mut ended, &mut result);
        if light.iter().all(|item| ended.contains_key(&item.name)) {
            if !passed(light, &ended) {
                for item in heavy {
                    if !ended.contains_key(&item.name) {
                        result.not_run.push((item, format!("[SKIP] {}: not run, the light stage failed", item.name)));
                    }
                }
                return result;
            }
            stage = heavy;
            leave_out(heavy, &mut ended, &mut result);
        }
        let mut active: Vec<_> = self.items.iter().filter(|i| running.contains(&i.name)).collect();
        for item in stage {
            if !running.contains(&item.name)
                && !ended.contains_key(&item.name)
                && item.needs.iter().all(|n| ended.get(n) == Some(&Status::Passed))
                && self.fits(item, &active)
            {
                result.start.push(item);
                active.push(item);
            }
        }
        result
    }
}
