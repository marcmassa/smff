//! The modules that a project has chosen, as an update sees them. What it leaves out is judged by the catalogue of the release.

use crate::data::*;
use kernel::optional::Module;

use crate::data::list as texts;
use crate::manifest::{Edit, same};

/// The list of a project, and what of it this release no longer has: `team` was retired, and a list that names it is still read.
pub struct Chosen {
    /// None: it has no list, which is every module.
    pub names: Option<Vec<String>>,
    pub retired: Vec<String>,
}

/// The modules that `--modules` asks for, in the order of the release.
fn asked(release: &Release, names: &[String]) -> Found<Vec<String>> {
    let names = optional::valid(&texts(names), &release.catalogue, "--modules")?;
    Ok(release.catalogue.names().filter(|name| has(&names, name)).map(String::from).collect())
}

fn chosen(case: &Case) -> Found<Chosen> {
    let (release, manifest) = (case.release, optional::manifest(case.root)?);
    let Some(said) = manifest.get("modules") else { return Ok(Chosen { names: None, retired: Vec::new() }) };
    let is_retired = |name: &Value| {
        let known = |all: &Catalogue| name.text().is_some_and(|name| all.get(name).is_some());
        !known(&release.catalogue) && (name.text() == Some("team") || case.theirs.as_ref().is_some_and(known))
    };
    let place = format!("\"modules\" in {MANIFEST}");
    let Some(all) = said.list() else {
        return optional::valid(said, &release.catalogue, &place).map(|names| Chosen { names: Some(names), retired: Vec::new() });
    };
    let (retired, names): (Vec<Value>, Vec<Value>) = all.iter().cloned().partition(is_retired);
    let names = optional::valid(&Value::List(names), &release.catalogue, &place)?;
    Ok(Chosen { names: Some(names), retired: strings(&retired) })
}

/// Of these paths, those that the release gives to a module that the project leaves out, with that module.
pub fn left_out<'a>(
    case: &Case,
    names: Option<&[String]>,
    paths: impl Iterator<Item = &'a String>,
) -> Found<BTreeMap<String, String>> {
    let release = case.release;
    let names = match names {
        Some(names) => Some(asked(release, names)?),
        None => chosen(case)?.names,
    };
    let Some(names) = names else { return Ok(BTreeMap::new()) };
    // An export can have a part of the modules: that one is not there is no order to remove it.
    for module in names.iter().filter_map(|name| release.catalogue.get(name)) {
        let absent: Vec<&str> = module.paths.iter().map(String::as_str).filter(|path| !release.has(path)).collect();
        if !absent.is_empty() {
            return refuse!(
                "the release does not have the module {}, which the project selects; missing files: {}",
                quoted(&module.name),
                absent.join(", ")
            );
        }
    }
    let out = |path: &String| {
        let module = owner(path, &release.catalogue).filter(|module| !has(&names, module))?;
        Some((path.clone(), module.to_string()))
    };
    Ok(paths.filter_map(out).collect())
}

/// The commands of a manifest that a module could have: their name, their file, and all of each one.
fn commands(manifest: &Value) -> Vec<(&str, &str, &Value)> {
    let all = manifest.get("commands").and_then(Value::list).unwrap_or_default();
    all.iter().filter_map(|one| Some((one.get("name")?.text()?, one.get("body_file")?.text()?, one))).collect()
}

fn shipped(release: &Release) -> Value {
    base::json::parse(&release.text(MANIFEST)).unwrap_or(Value::Null)
}

/// The modules of `names` whose first files come now: the inventory of the project has none of theirs.
fn arrived<'a>(all: &Catalogue, installed: &Record, actions: &[Action], names: impl Iterator<Item = &'a str>) -> Vec<&'a str> {
    let known: BTreeSet<_> = installed.files.keys().filter_map(|path| owner(path, all)).collect();
    let come: BTreeSet<_> = actions.iter().filter(|one| one.act == Act::Add).filter_map(|one| owner(&one.path, all)).collect();
    names.filter(|name| come.contains(name) && !known.contains(name)).collect()
}

/// What `--modules` does beyond the files of the modules.
pub struct Selected {
    pub list: Vec<String>,
    pub come: Vec<String>,
    pub leave: Vec<String>,
    /// The commands that enter in the manifest and that leave it.
    pub add: Vec<String>,
    pub take: Vec<String>,
    /// Those that somebody wrote, and why they stay.
    pub kept: Vec<(String, &'static str)>,
    pub manifest: Piece,
}

impl Selected {
    /// It also says in the actions what comes with a module, and that the manifest changes.
    pub fn look(case: &Case, names: &[String], plan: &mut Plan) -> Found<Self> {
        let &Case { root, release, .. } = case;
        let (all, list) = (&release.catalogue, asked(release, names)?);
        if let State::Blocked(why) = state(root, MANIFEST)? {
            return refuse!("{MANIFEST} cannot be changed: {why}");
        }
        let Some(mut now) = piece(root, MANIFEST)? else { return refuse!("the project has no {MANIFEST}") };
        let (manifest, ships) = (optional::manifest(root)?, shipped(release));
        let had = chosen(case)?.names;
        let had_it = |name: &str| had.as_ref().is_none_or(|had| has(had, name));
        let here = |name: &str| had_it(name) || plan.leaves.values().any(|module| module == name);
        let leave: Vec<String> = all.names().filter(|name| here(name) && !has(&list, name)).map(String::from).collect();
        let first = arrived(all, &case.installed, &plan.actions, list.iter().map(String::as_str));
        let come: Vec<String> = list.iter().filter(|name| !had_it(name) || first.contains(&name.as_str())).cloned().collect();

        let mut needed = Vec::new();
        for module in &leave {
            let settings = optional::needs(root, module, &release.root)?;
            if !settings.is_empty() {
                needed.push(format!(
                    "{} in {MANIFEST} needs the module {}, which would leave",
                    settings.join(", "),
                    quoted(module)
                ));
            }
        }
        if !needed.is_empty() {
            return refuse!(
                "{}: nothing was changed. Set it to false, or change that check, or keep the module",
                needed.join("; ")
            );
        }
        for one in plan.actions.iter_mut().filter(|one| one.act == Act::Add) {
            if let Some(module) = owner(&one.path, all).filter(|module| has(&come, module)) {
                one.reason = format!("module {module} selected");
            }
        }

        let (ours, theirs) = (commands(&manifest), commands(&ships));
        let of = |file: &str, names: &[String]| owner(file, all).is_some_and(|module| has(names, module));
        let (mut add, mut take, mut kept) = (Vec::new(), Vec::new(), Vec::new());
        for (name, _, entry) in ours.iter().filter(|(_, file, _)| of(file, &leave)) {
            match theirs.iter().find(|(.., one)| same(one, entry)) {
                Some((_, _, one)) => take.push(*one),
                None => kept.push((name.to_string(), "changed here; its module leaves")),
            }
        }
        for (name, file, entry) in theirs.iter().filter(|(_, file, _)| of(file, &come)) {
            if ours.iter().any(|(_, one, _)| plain(one).eq(plain(file))) {
                continue;
            }
            if ours.iter().any(|(one, ..)| one == name) {
                kept.push((name.to_string(), "of the project; the one of the module is not added"));
            } else {
                add.push(*entry);
            }
        }
        take.dedup();
        let called = |all: &[&Value]| all.iter().filter_map(|one| one.get("name")?.text()).map(String::from).collect();
        let (added, taken) = (called(&add), called(&take));
        let wanted = (manifest.get("modules").is_some() || !leave.is_empty()).then_some(&list[..]);
        let edit = Edit { list: wanted, take, add, shipped: theirs.iter().map(|(.., one)| *one).collect() };
        let Ok(text) = std::str::from_utf8(&now.bytes) else { return refuse!("{MANIFEST} is not text") };
        let (before, text) = (sha256(&now.bytes), edit.text(text)?);
        now.bytes = text.into_bytes();
        let after = sha256(&now.bytes);
        if after != before {
            plan.actions.retain(|one| one.path != MANIFEST);
            plan.actions.push(Action {
                path: MANIFEST.into(),
                act: Act::Replace,
                reason: "its modules and their commands".into(),
                current: Some(before),
                new: Some(after),
            });
            plan.actions.sort_by(|one, two| one.path.cmp(&two.path));
        }
        Ok(Self { come, leave, add: added, take: taken, kept, manifest: now, list })
    }

    pub fn json(&self) -> Value {
        let kept = |(name, why): &(String, &str)| object([("name", text(name)), ("reason", text(*why))]);
        let kept = Value::List(self.kept.iter().map(kept).collect());
        let commands = dict([("add", texts(&self.add)), ("kept", kept), ("take", texts(&self.take))]);
        object([
            ("come", texts(&self.come)),
            ("commands", Value::Dict(commands)),
            ("leave", texts(&self.leave)),
            ("list", texts(&self.list)),
        ])
    }

    pub fn lines(&self) -> Vec<String> {
        let [list, come, leave] =
            [&self.list, &self.come, &self.leave].map(|names| if names.is_empty() { "none".into() } else { names.join(", ") });
        let mut lines = vec![format!("  modules  {list}  (come: {come}; leave: {leave})")];
        lines.extend(self.add.iter().map(|name| format!("  command  /{name} enters the manifest")));
        lines.extend(self.take.iter().map(|name| format!("  command  /{name} leaves the manifest")));
        lines.extend(self.kept.iter().map(|(name, why)| format!("  command  /{name} stays in the manifest: {why}")));
        lines
    }
}

/// The parts of a path, however it is written.
fn plain(name: &str) -> impl Iterator<Item = &str> {
    name.split('/').filter(|part| !matches!(*part, "" | "."))
}

/// A line for each module of these paths that is not whole in the project.
pub fn lacking(root: &Path, all: &Catalogue, paths: &[&str]) -> Found<Vec<String>> {
    let mut found = Vec::new();
    for module in all.modules.iter().filter(|module| paths.iter().any(|path| owner(path, all) == Some(&module.name))) {
        let mut absent = Vec::new();
        for name in &module.paths {
            if there(root, name)?.is_none() {
                absent.push(name.as_str());
            }
        }
        if !absent.is_empty() {
            let name = quoted(&module.name);
            found.push(format!("the module {name} is not complete: {} is not here", absent.join(", ")));
        }
    }
    Ok(found)
}

pub fn notes(case: &Case, plan: &Plan) -> Found<Vec<String>> {
    let &Case { root, release, .. } = case;
    let (all, manifest) = (&release.catalogue, optional::manifest(root)?);
    let Chosen { names: list, retired } = match &plan.modules {
        Some(change) => Chosen { names: Some(change.list.clone()), retired: Vec::new() },
        None => chosen(case)?,
    };
    let names: Vec<&str> = list.as_ref().map_or_else(|| all.names().collect(), |list| list.iter().map(String::as_str).collect());
    let with = |has: &dyn Fn(&str) -> bool| all.names().filter(|name| has(name)).collect::<Vec<_>>().join(",");
    let mut found = Vec::new();

    let leaving = plan.leaving();
    // With --modules they were asked for, and what needs them was looked at.
    let is_said = |module: &&Module| plan.modules.is_none() && leaving.contains(module.name.as_str());
    let leave: Vec<&Module> = all.modules.iter().filter(is_said).collect();
    // One list for all: with it none leaves.
    let stay = with(&|name| names.contains(&name) || leave.iter().any(|module| module.name == name || has(&module.needs, name)));
    for module in &leave {
        found.push(format!(
            "the module {} leaves: \"modules\" in {MANIFEST} does not have it. What goes: {}. To keep it, plan and apply with \
             --modules={stay}",
            quoted(&module.name),
            module.purpose
        ));
    }
    for module in &leave {
        let settings = optional::needs(root, &module.name, &release.root)?;
        if !settings.is_empty() {
            found.push(format!(
                "{} is on in {MANIFEST} and needs the module {}, which this plan removes: check.sh would fail",
                settings.join(", "),
                quoted(&module.name)
            ));
        }
    }
    for name in retired {
        found.push(format!(
            "{MANIFEST} has the module {} in \"modules\", and this version no longer has it: take it out of that list after \
             the update",
            quoted(&name)
        ));
    }

    let mut deleted: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    for one in &plan.actions {
        let Some(module) = owner(&one.path, all) else { continue };
        let (path, name, chosen) = (&one.path, quoted(module), names.contains(&module));
        if one.act == Act::Keep && one.current.is_some() && leaving.contains(module) {
            found.push(format!("{path} stays, though its module {name} leaves: update-keep made it the project's"));
        } else if one.act == Act::Keep && one.current.is_none() && chosen {
            found.push(format!(
                "the module {name} is not complete without {path}, which update-keep made the project's: copy it from the \
                 SMFF checkout"
            ));
        } else if chosen && one.reason == "deleted locally" {
            deleted.entry(module).or_default().push(path);
        }
    }
    for (module, paths) in deleted {
        found.push(format!(
            "the module {} is not complete without {}, deleted here. In the SMFF checkout, run after this: {}",
            quoted(module),
            paths.join(", "),
            order("update-accept", root, &paths)
        ));
    }

    if plan.modules.is_some() {
        return Ok(found);
    }
    let arrived = arrived(all, &case.installed, &plan.actions, names.iter().copied());
    if !arrived.is_empty() && list.is_none() {
        let without = with(&|name| !arrived.contains(&name));
        found.push(format!(
            "modules that arrive: {}. The project has no \"modules\" in {MANIFEST}, so an update brings them all. To leave \
             them out, plan and apply with --modules={}",
            arrived.join(", "),
            if without.is_empty() { "none" } else { &without }
        ));
    }
    for (name, file, _) in commands(&shipped(release)) {
        if let Some(module) = owner(file, all).filter(|module| arrived.contains(module))
            && !commands(&manifest).iter().any(|(_, theirs, _)| plain(theirs).eq(plain(file)))
        {
            found.push(format!(
                "the module {} comes without its command /{name}: only --modules writes in {MANIFEST}. Plan and apply with \
                 --modules={}",
                quoted(module),
                with(&|name| names.contains(&name))
            ));
        }
    }
    Ok(found)
}
