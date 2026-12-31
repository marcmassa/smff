//! The answer of each address of the data, as JSON.
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use crate::agents::Worked;
use crate::catalogue::{catalogue, drawn, present};
use crate::clock::{asked, now};
use crate::digest::crc32;
use crate::documents::{Report, answer, report, reports, spec};
#[path = "actions.rs"]
mod actions;
#[path = "ordered.rs"]
mod ordered;
#[path = "orders.rs"]
mod orders;
#[path = "reports.rs"]
mod reports;
use crate::files::responds;
use crate::help::Help;
use crate::json::{Json, Object, Value};
use crate::measures::measures;
use crate::model::Model;
use crate::moments::{moments, waiting};
use crate::pages::Pages;
use crate::project_map::Maps;
use crate::projects::{One, Projects, Told};
use crate::raw::Raw;
use crate::swarm::{daily, settle, swarm};
use crate::sync::{guarded, locked};
use crate::tests_run::last_runs;
use crate::timeline::{overview, timeline};
use desk::{creation::Creation, orders::Orders};
#[path = "talks.rs"]
mod talks;
#[path = "tip.rs"]
mod tip;
#[path = "updates.rs"]
mod updates;
use crate::trouble::{Found, Notes, Problem, wrong};

/// JSON that is already written.
struct Written<'a>(&'a str);

impl Json for Written<'_> {
    fn write(&self, out: &mut String) {
        out.push_str(self.0);
    }
}

/// `{"projects": [...]}`, with each one as `put` writes it, side by side with the others.
fn projects(ones: &[One], put: impl Fn(&One, &mut Object) + Sync) -> String {
    format!("{{\"projects\": {}}}", rows(ones, put))
}

fn rows<T: Sync>(ones: &[T], put: impl Fn(&T, &mut Object) + Sync) -> String {
    format!("[{}]", crate::sync::each(ones, |one| written(|object| put(one, object))).join(", "))
}

fn written(put: impl FnOnce(&mut Object)) -> String {
    let mut said = String::new();
    let mut object = Object::new(&mut said);
    put(&mut object);
    object.end();
    said
}

/// A project that could not be read, or is being read.
fn put_bare(one: &One, why: Option<&String>, object: &mut Object) {
    let why = why.or(one.why.as_ref()).map(|why| Problem { code: "broken".into(), r#where: one.root.clone(), why: why.clone() });
    object.put("root", &one.root).put("name", &one.name).put("problems", why.as_slice());
}

fn put_late(one: &One, object: &mut Object) {
    if let Some(at) = one.late {
        object.put("late", &at);
    } else if one.is_reading {
        object.put("reading", &true);
    }
}

/// What `put` writes of a project, or why it could not: a fault in one hides no other.
fn put_each(one: &One, object: &mut Object, put: impl FnOnce(&Raw, &mut Object)) {
    let said = one.read.as_ref().map(|read| guarded(|| put(&read.raw, object)));
    if said != Some(Ok(())) {
        put_bare(one, said.and_then(Result::err).as_ref(), object);
    }
    put_late(one, object);
}

/// The measures, and the tests that failed in the last run of each suite. Folders with one `log` are of one repository.
fn put_measured(raw: &Raw, object: &mut Object) {
    let model = Model::new(raw);
    let mut failing = Vec::new();
    for (suite, run) in last_runs(&raw.tests, |_| true) {
        for test in run.get("failures").and_then(Value::list).unwrap_or_default() {
            failing.push(crate::values::dict!("suite" => suite, "test" => test.clone()));
        }
    }
    let log = if raw.git == Some(true) { raw.log.as_ref() } else { Some(&raw.root) };
    let measured = measures(&model, &moments(&model), now());
    object.put("root", &raw.root).put("log", &log).put("measures", &measured).put("failing", &failing);
}

fn told(raw: &Raw, with_measures: bool) -> Told {
    let model = Model::new(raw);
    let moments = moments(&model);
    let marks = if with_measures {
        let measured = written(|object| put_measured(raw, object));
        crate::values::dict!("measures" => i64::from(crc32(measured.as_bytes())))
    } else {
        Value::Dict(Vec::new())
    };
    Told {
        waiting: waiting(&model, &moments),
        moments: moments.to_json(),
        past: crc32(timeline(&model).to_json().as_bytes()),
        marks,
    }
}

/// What a project that was read gives, before the projects are looked at together.
struct Seen {
    reports: Vec<Report>,
    features: Arc<Vec<crate::raw::Feature>>,
    orders: Orders,
    problems: Vec<Problem>,
    checks: Option<bool>,
    overview: crate::timeline::Overview,
    told: Told,
    working: Vec<Worked>,
}

/// None for a project that was not read; an error for one in which the panel fails.
type Outcome = Option<Result<Seen, String>>;

fn seen(one: &One, now: i64, with_measures: bool, paths: Option<&std::ffi::OsString>) -> Outcome {
    let read = one.read.as_ref()?;
    Some(guarded(|| {
        let (raw, mut notes) = (&*read.raw, Notes::default());
        let answers = responds(&one.root);
        let paths = paths.filter(|_| answers);
        let reports = reports(raw.log.as_deref().filter(|_| answers), &mut notes);
        let mut orders = orders::of(raw, paths);
        notes.problems.append(&mut orders.problems);
        let problems = raw.problems.iter().cloned().chain(notes.problems).collect();
        let mut working = swarm(&ordered::worked(&orders, raw), None, now);
        working.retain(|one| one.working == Some(true));
        let mut seen = Seen {
            reports,
            features: raw.features.clone(),
            orders,
            problems,
            checks: answers.then(|| crate::project_fields::checks(&one.root, raw)).flatten(),
            overview: overview(&Model::new(raw), now),
            told: read.told(|raw| told(raw, with_measures)),
            working,
        };
        if let Some(paths) = paths {
            seen.check_approvals(raw, paths);
        }
        seen
    }))
}

fn put_seen(one: &One, seen: &Seen, framework: Option<&String>, object: &mut Object) {
    let Some(raw) = one.read.as_ref().map(|read| &read.raw) else { return };
    object.put("root", &raw.root).put("name", &raw.name).put("at", &raw.at).put("git", &raw.git).put("main", &raw.main);
    object.put("cut", &raw.cut).put("worktrees", &raw.worktrees).put("features", &seen.features).put("specs", &raw.specs);
    object.put("branches", &raw.branches).put("verifications", &raw.verifications).put("skipped", &raw.skips());
    object.put("clis", &raw.clis).put("problems", &seen.problems).put("reports", &seen.reports);
    object.put("checks", &seen.checks).put("overview", &seen.overview);
    object.put("framework", &framework.map(|said| Written(said))).put("waiting", &seen.told.waiting);
    object.put("moments", &Written(&seen.told.moments)).put("past", &seen.told.past).put("marks", &seen.told.marks);
}

pub struct Answers {
    pub pages: Pages,
    projects: Arc<Projects>,
    /// The checkout that this program is of, whose catalogue is shown.
    home: Option<String>,
    reports: Mutex<reports::Reports>,
    help: Arc<Help>,
    maps: Arc<Maps>,
    updates: updates::Given,
    held: talk::panel::Held,
    creation: Creation,
    actions: actions::Actions,
    /// What the page saw of a folder is what can be added.
    pub(crate) looks: look::looks::Looks,
    digests: Mutex<HashMap<String, Vec<(String, String)>>>,
    commits: Mutex<HashMap<String, Option<String>>>,
}

impl Answers {
    pub fn stop(&self) {
        self.held.stop();
        self.looks.workers.stop();
        self.actions.stop();
        self.creation.stop();
        self.help.stop();
    }

    /// The names of the values that an address takes; None for one that is no address of the data.
    pub fn names(&self, address: &str) -> Option<&'static [&'static str]> {
        Some(match address {
            "/data" | "/line" | "/modules" => &[],
            "/action" => &["id"],
            "/place" if self.pages.has("create") => &["folder"],
            "/create" if self.pages.has("create") => &["project"],
            "/room" if self.pages.has("room") => &["project", "digest", "from", "since"],
            "/measures" if self.pages.has("measures") => &[],
            "/orders" if self.pages.has("orders") => &[],
            "/order" if self.pages.has("orders") => &["project", "id"],
            "/talks" if self.pages.has("talk") => &[],
            "/talk" if self.pages.has("talk") => &["project", "id", "after", "mark"],
            "/agents" => &["day"],
            "/report" => &["id"],
            "/map" | "/tip" | "/update" => &["project"],
            "/plan" => &["project", "put", "take"],
            "/difference" => &["project", "file"],
            "/chain" | "/spec" => &["project", "feature"],
            _ => return None,
        })
    }

    pub fn new(projects: Arc<Projects>, home: Option<String>) -> Self {
        Answers {
            pages: Pages::new(home.as_deref()),
            projects,
            home,
            reports: Mutex::default(),
            digests: Mutex::default(),
            commits: Mutex::default(),
            help: Arc::default(),
            maps: Arc::default(),
            updates: updates::Given::default(),
            held: Default::default(),
            creation: Creation::default(),
            actions: actions::Actions::default(),
            looks: crate::itself::looks(),
        }
    }

    /// What an address gives; None when what it asks for is not there.
    pub fn answer(&self, address: &str, values: &[Option<String>]) -> Found<Option<String>> {
        let value = |place: usize| values.get(place).and_then(Option::as_deref);
        if value(0).is_some_and(|root| root.starts_with('/') && !responds(root)) {
            return wrong("slow");
        }
        let root = value(0).unwrap_or_default();
        let of_one = address != "/create" && self.names(address).is_some_and(|names| names.first() == Some(&"project"));
        if of_one && !self.projects.roots()?.iter().any(|one| one == root) {
            return Ok(None);
        }
        match address {
            "/data" => Ok(Some(self.data()?)),
            "/action" => self.actions.one(value(0)),
            "/create" if self.pages.has("create") => self.creations(value(0)).map(Some),
            "/place" if self.pages.has("create") => Ok(Some(self.creation.place(value(0)))),
            "/line" => self.line().map(Some),
            "/measures" if self.pages.has("measures") => self.measures().map(Some),
            "/modules" => self.modules().map(Some),
            "/orders" if self.pages.has("orders") => self.orders().map(Some),
            "/order" if self.pages.has("orders") => self.order(root, value(1)),
            "/agents" => self.agents(value(0)).map(Some),
            "/room" if self.pages.has("room") => {
                let page = value(1).map(|key| (key, value(2).and_then(|n| n.parse().ok()).unwrap_or_default()));
                room::answer(root, page, value(3)).map(Some)
            }
            "/talks" => self.talks().map(Some),
            "/talk" => self.talk(root, values),
            "/map" => self.maps.answer(root, &self.projects.roots()?).map(Some),
            "/chain" => self.chain(root, value(1)),
            "/report" => self.report(value(0)),
            "/update" => self.update(root).map(Some),
            "/tip" => self.tip(root).map(Some),
            "/plan" => self.plan(root, value(1), value(2)),
            "/difference" => self.difference(root, value(1)),
            "/spec" => self.spec(root, value(1)),
            _ => Ok(None),
        }
    }

    /// Every project, and what each one gives. Two folders of one repository share its reports: they are of the first.
    fn seen(&self) -> Found<(Vec<One>, Vec<Outcome>)> {
        let (ones, now) = (self.projects.each(true)?, now());
        let with_measures = self.pages.has("measures");
        let paths = self.order_paths(&ones);
        let mut all = crate::sync::each(&ones, |one| seen(one, now, with_measures, paths.as_ref()));
        let (mut held, mut talks) = (reports::Reports::default(), Vec::new());
        for (one, seen) in ones.iter().zip(&mut all) {
            if let Some(Ok(seen)) = seen {
                held.keep(&one.root, &mut seen.reports);
                ordered::link(&std::mem::take(&mut seen.orders), &mut seen.reports);
                seen.told.waiting.extend(self.talks_wait(&one.root, &mut talks));
            }
        }
        *locked(&self.reports) = held;
        self.projects.given();
        let whole = ones.iter().zip(&mut all).filter_map(|(one, seen)| Some((one, seen.as_mut()?.as_mut().ok()?)));
        let (mut raws, mut working, mut views) = (Vec::new(), Vec::new(), Vec::new());
        for (one, seen) in whole {
            let Some(read) = &one.read else { continue };
            raws.push((one.root.as_str(), &*read.raw));
            working.push(std::mem::take(&mut seen.working));
            views.push(&mut seen.overview);
        }
        settle(&raws, &mut working);
        for ((root, _), view) in raws.iter().zip(views) {
            view.working = working.iter().flatten().filter(|one| one.home.as_deref() == Some(root)).count();
        }
        drop(raws);
        Ok((ones, all))
    }

    fn data(&self) -> Found<String> {
        let (ones, all) = self.seen()?;
        let framework = self.projects.framework();
        let data = rows(&Vec::from_iter(ones.iter().zip(&all)), |(one, seen), object| {
            if let Some(Ok(seen)) = seen {
                put_seen(one, seen, framework.get(&one.root), object);
            } else {
                put_bare(one, seen.as_ref().and_then(|seen| seen.as_ref().err()), object);
                object.put("reports", &[] as &[Report]);
            }
            put_late(one, object);
        });
        let listed = crate::list::listed()?;
        Ok(written(|object| {
            object.put("projects", &Written(&data)).put("listed", &listed);
            self.actions.told().put(object);
        }))
    }

    /// What happened in each project. It is long and seldom changes: `past` of `/data` is another when it does.
    fn line(&self) -> Found<String> {
        let ones = self.projects.each(false)?;
        Ok(projects(&ones, |one, object| {
            put_each(one, object, |raw, object| {
                let said = timeline(&Model::new(raw)).to_json();
                object.put("root", &raw.root).put("timeline", &Written(&said));
            });
        }))
    }

    /// Asked as the line: `marks.measures` of `/data` is another when they change.
    fn measures(&self) -> Found<String> {
        let ones = self.projects.each(false)?;
        Ok(projects(&ones, |one, object| put_each(one, object, put_measured)))
    }

    fn modules(&self) -> Found<String> {
        // Like optional.ROOT, use the checkout that supplied the readers
        // when there is no runtime installation beside the binary.
        let home = self.home.as_deref().unwrap_or(crate::checkout::folder());
        let ((core, sized), modules) = (drawn(home)?, catalogue(home)?);
        let each = rows(&self.projects.roots()?, |root, object| {
            let has = responds(root).then(|| present(root, &modules)).flatten();
            let (needs, can) = crate::module_choices::of(root, &modules, has.as_ref());
            object.put("root", root).put("has", &has).put("needs", &needs).put("can", &can);
        });
        Ok(written(|object| {
            object.put("core", &core).put("modules", &sized).put("projects", &Written(&each));
        }))
    }

    /// The sub-agents and the sessions of a day. An error for a day that is none.
    fn agents(&self, day: Option<&str>) -> Found<String> {
        let day = day.map(asked).transpose().or_else(wrong)?;
        let ones = self.projects.each(false)?;
        let read: Vec<_> = ones.iter().filter_map(|one| Some((&*one.root, &*one.read.as_ref()?.raw))).collect();
        let paths = self.order_paths(&ones);
        let joined = crate::sync::each(&read, |(_, raw)| {
            let orders = orders::of(raw, paths.as_ref());
            (ordered::worked(&orders, raw), orders)
        });
        let raws: Vec<_> = read.iter().zip(&joined).map(|((root, _), (raw, _))| (*root, raw)).collect();
        let told = daily(&raws, day, now()).into_iter().zip(&joined);
        let told: HashMap<_, _> = raws.iter().map(|(root, _)| *root).zip(told).collect();
        let whole = ones.iter().filter_map(|one| Some((one.root.clone(), one.read.as_ref()?.raw.clone())));
        let whole = Arc::new(whole.collect());
        Ok(projects(&ones, |one, object| {
            object.put("root", &one.root);
            match told.get(&*one.root) {
                Some((said, (_, orders))) => {
                    orders.put_problems(object);
                    let given = self.maps.given(&whole, &one.root, &said.agents);
                    object.put("agents", &ordered::agents(orders, &said.agents, &given)).put("days", &said.days)
                }
                None => object.put("agents", &[] as &[Worked]).put("days", &[] as &[usize]),
            };
        }))
    }

    /// The steps of a feature, as the last answer of `/data` read its project.
    fn chain(&self, root: &str, key: Option<&str>) -> Found<Option<String>> {
        let Some((key, read)) = key.zip(self.last_read(root)?) else { return Ok(None) };
        self.maps.chain(root, key, read.raw)
    }

    fn last_read(&self, root: &str) -> Found<Option<crate::projects::Read>> {
        if self.projects.known(root).is_none() {
            self.seen()?;
        }
        Ok(self.projects.known(root))
    }

    fn report(&self, number: Option<&str>) -> Found<Option<String>> {
        let Some(number) = number else { return Ok(None) };
        let held = |answers: &Self| locked(&answers.reports).get(number);
        let found = match held(self) {
            None => {
                self.seen()?;
                held(self)
            }
            found => found,
        };
        Ok(found.and_then(|found| {
            let text = report(&found.path)?;
            Some(written(|object| {
                found.put(object);
                object.put("text", &text).put("answer", &answer(&found.path));
            }))
        }))
    }

    /// Only pairs from a complete, approvable read. An unrelated task digest
    /// shown in the same project does not belong to this spec.
    pub fn listed_spec(&self, root: &str, digest: &str, tasks: &str) -> bool {
        locked(&self.digests).get(root).is_some_and(|pairs| pairs.iter().any(|(d, t)| d == digest && t == tasks))
    }

    /// The texts of a feature, as they are now, of a project of the list.
    fn spec(&self, root: &str, key: Option<&str>) -> Found<Option<String>> {
        let Some(said) = self.last_read(root)?.zip(key).and_then(|(read, key)| spec(&read.raw, key)) else { return Ok(None) };
        let d = &said.decision;
        if d.can == Some("approve")
            && let Some(pair) = d.digest.clone().zip(d.tasks.clone())
        {
            let mut given = locked(&self.digests);
            let held = given.entry(root.into()).or_default();
            if !held.contains(&pair) {
                held.push(pair)
            }
        }
        Ok(Some(said.to_json()))
    }
}
