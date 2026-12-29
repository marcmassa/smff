//! How the last commit of a change is (R5). The rules of the checks, the reviews and the orders are those of
//! the Python, read again here: `tests/test_changes_rules.py` asks both.
use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions, TryLockError};
use std::io::{Read, Write};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{cut, from_system};
use kernel::git_state::is_object_id;
use kernel::optional;
use kernel::python::utf8;
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::{FEATURE_LIST, parse_json};

use crate::aside::Aside;
use crate::git::{seen, told};
use crate::inner::at;
use crate::list::{Change, Project, named};
use crate::tree::{self, Blob};

const LARGEST: u64 = 8 << 20;

/// `proof_code._is_code`: what is not a record.
pub fn is_code(name: &str) -> bool {
    let spec = name.strip_prefix(".kiro/").unwrap_or(name).strip_prefix("specs/").and_then(|rest| rest.split_once('/'));
    let of_spec = spec.is_some_and(|(of, file)| {
        !["", "templates"].contains(&of) && ["requirements.md", "design.md", "tasks.md"].contains(&file)
    });
    !(name == FEATURE_LIST || name.starts_with("progress/") || name.starts_with(".harness/") || of_spec)
}

/// `git_candidate.STATE_PATHS`: the records that a team can still write when a work is reviewed.
pub fn is_state(name: &Name) -> bool {
    name.as_str() == FEATURE_LIST || name.as_str().starts_with("progress/")
}

/// `proof_code.code`: a digest of the code of a commit.
pub fn code(aside: &Aside, commit: &str) -> Found<String> {
    let said = aside.git().ask(&["ls-tree", "-r", "-z", commit])?;
    let name = |entry: &[u8]| from_system(entry.splitn(2, |byte| *byte == b'\t').nth(1).unwrap_or_default());
    let code: Vec<&[u8]> = said.split(|byte| *byte == 0).filter(|entry| is_code(&name(entry))).collect();
    Ok(sha256(&code.join(&0)))
}

/// `proof_runs.runs`, for one code: the last whole run of the checks that passed on it. A broken file is an error here.
pub fn run(common: &Path, code: &str) -> Found<Option<Value>> {
    let runs = json(safe_fs::read(common, &Name::new("smff/checks.json")?, Some(LARGEST))?, "smff/checks.json")?;
    Ok(runs.and_then(|runs| runs.get(code).filter(|run| run.dict().is_some()).cloned()))
}

fn json(said: Option<Vec<u8>>, name: &str) -> Found<Option<Value>> {
    let Some(said) = said else { return Ok(None) };
    let found = parse_json(&utf8(said)?, name)?;
    if found.dict().is_none() { wrong(format!("{name} is not an object of JSON")) } else { Ok(Some(found)) }
}

/// Where the records are read: in a folder, or in a commit when no folder has it.
pub enum Records<'a> {
    Folder(&'a Path),
    Commit(&'a Aside, BTreeMap<Name, Blob>),
}

impl<'a> Records<'a> {
    pub fn new(aside: &'a Aside, folder: Option<&'a Path>, commit: &str) -> Found<Self> {
        Ok(match folder {
            Some(folder) => Self::Folder(folder),
            None => Self::Commit(aside, tree::files(aside, commit)?),
        })
    }

    pub fn read(&self, name: &str) -> Found<Option<Value>> {
        let file = Name::new(name)?;
        let said = match self {
            Self::Folder(folder) => safe_fs::read(folder, &file, Some(LARGEST))?,
            Self::Commit(aside, files) => tree::blob(aside, files, &file)?,
        };
        json(said, name)
    }

    /// What it says of a team policy; None without settings.
    fn policy(&self) -> Found<Option<Value>> {
        let settings = self.read(optional::MANIFEST)?;
        Ok(settings.map(|all| all.get("team_policy").filter(|one| one.is_true()).cloned().unwrap_or(Value::Null)))
    }

    /// The feature with a name. The Python is given one of two with the same. Here only the name is known, so nobody can say of which
    /// one the work is.
    fn entry(&self, feature: &str) -> Found<Option<Value>> {
        let list = self.read(FEATURE_LIST)?;
        let features = list.as_ref().and_then(|list| list.get("features")?.list()).unwrap_or_default();
        let named: Vec<&Value> = features.iter().filter(|one| text(one, "name") == Some(feature)).collect();
        match named[..] {
            [] => Ok(None),
            [one] => Ok(Some(one.clone())),
            _ => wrong(format!("more than one feature is called {}", seen(feature))),
        }
    }

    /// `proofs._read`: the last review of the feature with this name; Null when it has none, None without such a feature.
    pub fn review(&self, feature: &str) -> Found<Option<Value>> {
        let Some(entry) = self.entry(feature)? else { return Ok(None) };
        if !entry.get("proofs").is_some_and(Value::is_true) {
            return Ok(Some(Value::Null));
        }
        let name = format!("progress/proofs/{feature}.json");
        let Some(proof) = self.read(&name)? else { return Ok(Some(Value::Null)) };
        // What is 1 for Python.
        let first = matches!(proof.get("format_version"), Some(Value::Int(1) | Value::Bool(true)))
            || proof.get("format_version") == Some(&Value::Float(1.0));
        let of = proof.get("feature_id").filter(|id| id.is_true());
        if !first || of.is_none_or(|id| id.text().is_some() && Some(id) != entry.get("id")) {
            return wrong(format!("{} is of another version, or of another feature", seen(&name)));
        }
        match proof.get("review") {
            None => Ok(Some(Value::Null)),
            Some(review) if review.dict().is_some() => Ok(Some(review.clone())),
            Some(_) => wrong(format!("the review of {} is not an object", seen(&name))),
        }
    }
}

/// `order_record.holder`: the order that works in a folder, which can change it at any moment.
pub fn order(common: &Path, folder: &Path) -> Found<Option<String>> {
    let Some(turn) = turn(common, folder)?.filter(|turn| turn.exists()) else { return Ok(None) };
    let file = File::open(turn)?;
    match file.try_lock_shared() {
        Ok(()) => Ok(None),
        Err(TryLockError::Error(why)) => Err(why.into()),
        Err(TryLockError::WouldBlock) => {
            let mut said = Vec::new();
            file.take(100).read_to_end(&mut said)?;
            Ok(Some(from_system(&said).split_whitespace().next().unwrap_or("one that begins").into()))
        }
    }
}

/// `order_record.lock`: while this is held no order begins in the folder. None in a repository that had no order.
pub fn hold<'a>(common: &Path, folder: &Path, others: impl Iterator<Item = &'a Path>) -> Found<Option<File>> {
    let Some(turn) = turn(common, folder)? else { return Ok(None) };
    let works = |order: &str, place: &Path| {
        let (order, place) = (seen(order), named(place));
        wrong(format!(
            "{order} works in {place}, or left something there. Wait, or end it: ./.agents/bootstrap.sh order --stop=<id>"
        ))
    };
    let mut file = OpenOptions::new().read(true).write(true).create(true).truncate(false).mode(0o600).open(turn)?;
    match file.try_lock() {
        Ok(()) => (),
        Err(TryLockError::Error(why)) => return Err(why.into()),
        Err(TryLockError::WouldBlock) => {
            return works(&order(common, folder)?.unwrap_or_else(|| "an order".into()), folder);
        }
    }
    file.set_len(0)?;
    file.write_all(b"save write")?;
    // Its own first: of two that begin at once, one sees the other.
    for around in others.filter(|other| *other != folder && folder.starts_with(other)) {
        if let Some(order) = order(common, around)? {
            return works(&order, around);
        }
    }
    Ok(Some(file))
}

/// The file of the turn of a folder, which can be missing; None without orders.
fn turn(common: &Path, folder: &Path) -> Found<Option<PathBuf>> {
    for name in ["smff", "smff/orders"] {
        match at(common, name)? {
            None => return Ok(None),
            Some(said) if !said.is_dir() => return wrong(format!("{name} is not a folder")),
            _ => (),
        }
    }
    let said = fs::metadata(folder)?;
    let name = format!("smff/orders/.turn-{}-{}", said.dev(), said.ino());
    match at(common, &name)? {
        Some(said) if !said.is_file() => wrong(format!("{name} is not a file")),
        _ => Ok(Some(common.join(name))),
    }
}

#[derive(Default)]
pub struct Feature {
    pub id: String,
    pub status: String,
    /// Where it is in progress: its review is recorded only there.
    pub folder: Option<PathBuf>,
    /// Its start is noted there: without that no review is.
    pub noted: bool,
    /// Every record of a review of this version lets it in.
    pub reviewed: bool,
    /// Under a team policy, who reviews, and whether the work is of those that need less.
    pub team: Option<(Vec<String>, bool)>,
    /// Under it, what was proved is of the last commit, which is not done; and whether that one is approved.
    pub proved: Option<bool>,
}

pub struct States<'a> {
    project: &'a Project,
    main: Records<'a>,
    /// The policy of the team, or Null.
    team: Value,
}

pub struct State {
    pub checks: String,
    pub reviews: Vec<String>,
    pub order: Option<String>,
}

impl<'a> States<'a> {
    pub fn new(project: &'a Project) -> Found<Self> {
        let main = Records::new(&project.aside, project.main.folder.as_deref(), project.main.tips()[0])?;
        let team = main.policy()?.unwrap_or(Value::Null);
        Ok(Self { project, main, team })
    }

    /// The settings of the main line, not those that the change can have written.
    pub fn manifest(&self) -> Found<Value> {
        Ok(self.main.read(optional::MANIFEST)?.unwrap_or(Value::Null))
    }

    /// With `dirty`, its folder has something that its last commit lacks, and nothing here is said of that.
    pub fn of(&self, change: &Change, dirty: bool) -> State {
        let aside = &self.project.aside;
        let this = if dirty { "its last commit, without what is not saved" } else { "this version" };
        let unknown = |why: Trouble| format!("not known: {}", seen(why.said()));
        let code = code(aside, &change.commit);
        let reviews = self.reviews(change, code.as_deref().ok(), this).unwrap_or_else(|why| vec![unknown(why)]);
        let checks = match code.and_then(|code| run(aside.shared_folder(), &code)) {
            Ok(Some(run)) => format!("a whole run passed on {this}, {}", moment(&run)),
            Ok(None) => format!("no whole run is noted in this computer that passed on {this}"),
            Err(why) => unknown(why),
        };
        let order = change.folder.as_ref().and_then(|folder| match order(aside.shared_folder(), folder) {
            Ok(name) => Some(format!("{} works in this folder, and can change what is shown", seen(&name?))),
            Err(why) => Some(unknown(why)),
        });
        State { checks, reviews, order }
    }

    pub fn feature(&self, change: &Change) -> Found<Option<Feature>> {
        let Some(name) = change.branch.as_deref().and_then(|branch| branch.rsplit('/').next()) else { return Ok(None) };
        let (aside, main) = (&self.project.aside, &self.project.main);
        let theirs = Records::new(aside, change.folder.as_deref(), &change.commit)?;
        let judges = |records: &Records| self.team.text().map(|file| records.read(file)).transpose();
        if theirs.policy()?.is_some_and(|its| its != self.team) || judges(&theirs)? != judges(&self.main)? {
            return wrong("the main line and the change have another \"team_policy\", which says how it is reviewed");
        }
        let (code, mut found, mut decided) = (code(aside, &change.commit)?, None, None);
        for (records, folder) in [(&self.main, &main.folder), (&theirs, &change.folder)] {
            let Some(entry) = records.entry(name)? else { continue };
            let of = |word: &str| text(&entry, word).unwrap_or_default().to_string();
            let status = of("status");
            let one = found.get_or_insert_with(|| Feature { id: of("id"), status: status.clone(), ..Feature::default() });
            if one.id != of("id") {
                let (mine, its) = (seen(&one.id), seen(&of("id")));
                return wrong(format!("{} is the feature {mine} in the main line, and {its} in the change", seen(name)));
            }
            let works = status == "in_progress";
            if self.team.is_true() {
                // There a feature is done before its branch is let in, and only its records can change afterwards.
                let work = records.read(&format!("progress/work/{name}.json"))?.unwrap_or(Value::Null);
                let review = work.get("closing_review").unwrap_or(&Value::Null);
                let of = |word: &str| text(review, word).unwrap_or_default();
                let approved = of("decision") == "approved";
                if is_object_id(of("revision"))
                    && aside.files(of("revision"), &change.commit)?.iter().all(|file| is_state(&file.name))
                {
                    decided = Some(approved && decided != Some(false));
                    one.reviewed = decided == Some(true) && (one.reviewed || status == "done");
                }
                let light = text(&work, "risk") == Some("lightweight");
                one.team = Some((self.reviewers(light)?, light));
                one.folder = change.folder.clone().filter(|_| works);
                let of_this = |one: &Value| text(one, "revision") == Some(&change.commit);
                let checks = work.get("checks").and_then(Value::list).unwrap_or_default();
                one.proved = (works && checks.iter().chain([review]).any(of_this)).then_some(approved && of_this(review));
                one.status = status;
                continue;
            }
            if works && one.folder.is_none() {
                one.folder.clone_from(folder);
                one.noted = entry.get("proofs").is_some_and(Value::is_true)
                    && records.read(&format!("progress/proofs/{name}.json"))?.is_some();
            }
            let review = records.review(name)?.unwrap_or(Value::Null);
            if text(&review, "code") == Some(&code) {
                // With two that do not say the same, nobody knows which one is the last.
                let lets = matches!(text(&review, "decision"), Some("approved" | "waived"));
                one.reviewed = lets && decided != Some(false);
                decided = Some(one.reviewed);
            }
        }
        Ok(found)
    }

    /// The roles that can review. Only a person does what is not `light`.
    fn reviewers(&self, light: bool) -> Found<Vec<String>> {
        let policy = self.main.read(self.team.text().unwrap_or_default())?.unwrap_or(Value::Null);
        let person = |role: &&str| policy.get("roles").and_then(|all| all.get(role)?.get("kind")?.text()) == Some("human");
        let roles = policy.get("authority").and_then(|all| all.get("technical_review")?.list()).unwrap_or_default();
        Ok(roles.iter().filter_map(Value::text).filter(|role| light || person(role)).map(String::from).collect())
    }

    fn reviews(&self, change: &Change, code: Option<&str>, this: &str) -> Found<Vec<String>> {
        let Some(branch) = &change.branch else { return Ok(vec!["nobody: it has no branch, and so no feature".into()]) };
        if self.team.is_true() {
            return wrong("this project has a team policy, and its reviews are in progress/work");
        }
        let (aside, main) = (&self.project.aside, &self.project.main);
        let feature = branch.rsplit('/').next().unwrap_or_default();
        let mine = self.main.review(feature)?;
        let theirs = Records::new(aside, change.folder.as_deref(), &change.commit)?.review(feature)?;
        let mut found = Vec::new();
        if let Some(review) = mine.as_ref().filter(|review| review.is_true()) {
            let saved = main.folder.is_none()
                || Records::new(aside, None, main.tips()[0])?.review(feature).is_ok_and(|saved| saved == mine);
            let more = if saved { "" } else { ". This record is not saved in the main line" };
            found.push(line(review, code, this) + more);
        }
        if let Some(review) = theirs.as_ref().filter(|review| review.is_true() && theirs != mine) {
            found.push(format!("{}. This record came in the change itself, which can have written it", line(review, code, this)));
        }
        if found.is_empty() {
            let none = mine.is_none() && theirs.is_none();
            found.push(if none { "nobody: no feature has the name of its branch" } else { "nobody" }.into());
        }
        Ok(found)
    }
}

fn text<'a>(record: &'a Value, name: &str) -> Option<&'a str> {
    record.get(name).and_then(Value::text)
}

/// A text of a record of others, in one line and between quotes, so that it is not taken for what is said here.
fn word(record: &Value, name: &str) -> String {
    text(record, name).map_or("?".into(), |said| told(said, 200))
}

/// When it was, between quotes if it is no date.
pub fn date(said: &str) -> String {
    let is_date = said.len() < 40 && said.bytes().all(|one| one.is_ascii_digit() || b"-:.+TZ".contains(&one));
    if is_date { said.into() } else { told(said, 40) }
}

fn moment(record: &Value) -> String {
    text(record, "at").map_or("?".into(), date)
}

fn line(review: &Value, code: Option<&str>, this: &str) -> String {
    let said = match text(review, "decision") {
        Some("approved") => "approved by".into(),
        Some("changes_requested") => "changes asked for by".into(),
        Some("waived") => "waived by".into(),
        _ => format!("{}, by", word(review, "decision")),
    };
    let of = if code.is_some() && text(review, "code") == code {
        format!("of {this}")
    } else {
        let revision = text(review, "revision").filter(|said| is_object_id(said));
        let revision = revision.map_or_else(|| word(review, "revision"), |said| cut(said, 12).into());
        format!("of another version, {revision}, and not of {this}")
    };
    format!("{said} {}, {}, {of} ({})", word(review, "reviewer"), moment(review), word(review, "evidence_ref"))
}
