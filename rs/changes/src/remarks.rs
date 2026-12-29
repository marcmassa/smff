//! What is said of a change (R6, R7): lines of JSON in `progress/changes/`, which are only added. A remark is text of somebody. It is
//! shown and it is handed on, and nothing here takes one as an order, an approval or a yes.
use std::collections::BTreeSet;
use std::fs::File;
use std::io::{Read, stdin};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::Object;
use base::text::{cut, decoded, from_system, strip};
use kernel::git_state::moment;
use kernel::safe_fs::{self, Name};

use crate::git::{parts, seen};
use crate::ignored::ignored;
use crate::list::{Change, HERE, Project, SERVER, named};
use crate::look::Look;
use crate::said::{All, LARGEST, QUOTE, Remark, Solved, TEXT};
use crate::show;
use crate::tree::{self, REMARKS, within};

/// Two copies that say something each join without a conflict.
const JOIN: &str = "*.jsonl merge=union\n";
/// What an order gives to all that it starts.
const ORDER: &str = "SMFF_ORDER";

pub struct Remarks {
    /// Those that are open, and whether only the change itself has it: whoever made the change can have written it.
    pub open: Vec<(Remark, bool)>,
    pub solved: Vec<(Remark, Solved)>,
    /// Of the open ones, those that only the change itself says to be solved.
    pub claimed: Vec<Solved>,
    /// Each can be printed.
    pub notes: Vec<String>,
    length: usize,
    folder: PathBuf,
    file: Name,
}

/// The file of a change. The version of here and that of the server are the same change.
fn file(change: &Change) -> String {
    let name = change.branch.as_deref().unwrap_or(&change.name);
    let name = name.strip_prefix(HERE).or_else(|| name.strip_prefix(SERVER)).unwrap_or(name);
    let plain = |one: char| if one.is_ascii_alphanumeric() || one == '_' { one } else { '-' };
    let short: String = name.chars().map(plain).take(40).collect();
    format!("{REMARKS}/{short}-{}.jsonl", &sha256(name.as_bytes())[..12])
}

fn committed(project: &Project, commit: &str, file: &Name) -> Found<Option<Vec<u8>>> {
    let mut said = tree::blob(&project.aside, &tree::files(&project.aside, commit)?, file)?;
    said.iter_mut().for_each(|said| said.truncate(LARGEST as usize + 1));
    Ok(said)
}

/// The folder of the main line, or else that of the change, or that where it is asked.
fn place<'a>(project: &'a Project, change: &'a Change, root: &'a Path) -> &'a Path {
    project.main.folder.as_deref().or(change.folder.as_deref()).unwrap_or(root)
}

impl Remarks {
    /// What the folder where they are written has, and the main line; and then what the change itself has.
    pub fn of(project: &Project, change: &Change, root: &Path) -> Found<Self> {
        let (folder, file) = (place(project, change, root), Name::new(&file(change))?);
        let mut notes = Vec::new();
        // Without this one nobody knows what was said.
        let written = safe_fs::read_start(folder, &file, Some(LARGEST))?;
        let length = written.as_ref().map_or(0, Vec::len);
        if written.is_some() && !joins(folder)? {
            notes.push(format!(
                "{REMARKS}/.gitattributes has no `{}`: two copies that say something will conflict",
                JOIN.trim_end()
            ));
        }
        let tips = project.main.tips();
        let own = change.folder.as_deref().filter(|own| *own != folder);
        let mut all = [
            (false, Ok(written)),
            (false, committed(project, tips[0], &file)),
            (true, own.map_or(Ok(None), |own| safe_fs::read_start(own, &file, Some(LARGEST)))),
            (true, committed(project, &change.commit, &file)),
        ];
        let apart = project.main.folder.is_none();
        if apart {
            all.swap(0, 1); // the change can have written what the folder has
        }
        let (mut read, mut of_line) = (All::default(), 0);
        for (at, (inside, said)) in all.into_iter().enumerate() {
            match said {
                Ok(said) => {
                    let said = said.unwrap_or_default();
                    if said.len() as u64 > LARGEST {
                        let (name, most) = (seen(file.as_str()), LARGEST >> 20);
                        notes.push(format!("NOT KNOWN: {name} has more than {most} MB, and what is behind is not read"));
                    }
                    read.add(&said, inside);
                }
                Err(why) => notes.push(unread(&why)),
            }
            if at == 0 {
                of_line = read.remarks.len() + read.solved.len();
            }
        }
        if apart && read.remarks.len() + read.solved.len() > of_line {
            notes.push(
                "No folder has the main line, so the change itself can have written these remarks, and what solves them".into(),
            );
        }
        if !read.broken.is_empty() {
            let many = show::count(read.broken.len(), "line");
            notes.push(format!("NOT KNOWN: {many} of the remarks: broken, or with the name of another remark"));
        }
        // Only its last commit is known of the other version, and of the main line of the server.
        let twin = project.changes.iter().filter(|one| one.commit != change.commit && file.as_str() == self::file(one));
        for commit in tips.iter().skip(1).copied().chain(twin.map(|one| one.commit.as_str())) {
            let mut other = All::default();
            match committed(project, commit, &file) {
                Ok(said) => other.add(&said.unwrap_or_default(), true),
                Err(why) => notes.push(unread(&why)),
            }
            let new = other.names.keys().filter(|name| !read.names.contains_key(*name)).count()
                + other.solved.keys().filter(|name| !read.solved.contains_key(*name)).count();
            if new > 0 {
                let new = show::count(new, "line");
                notes.push(format!("The commit {} has {new} of remarks that are not here: bring it first", &commit[..12]));
            }
        }
        let (mut open, mut solved, mut claimed) = (Vec::new(), Vec::new(), Vec::new());
        for (remark, inside) in std::mem::take(&mut read.remarks) {
            let said = read.solved.get(&remark.id).map(|(said, _)| said.clone());
            match said {
                Some(said) if !read.is_open(&remark) => solved.push((remark, said)),
                said => {
                    claimed.extend(said);
                    open.push((remark, inside));
                }
            }
        }
        Ok(Self { open, solved, claimed, notes, length, folder: folder.into(), file })
    }

    fn add(&self, line: &str) -> Found<()> {
        if (self.length + line.len()) as u64 + 2 > LARGEST {
            return wrong(format!("{} has no more room, and what is behind would not be read", seen(self.file.as_str())));
        }
        let rules = Name::new(&format!("{REMARKS}/.gitattributes"))?;
        if safe_fs::read(&self.folder, &rules, Some(LARGEST))?.is_none() {
            safe_fs::replace(&self.folder, &rules, JOIN.as_bytes())?;
        }
        safe_fs::append(&self.folder, &self.file, line)
    }

    /// Writes a remark of a change as it is shown, of all of it or of one line of a file. It gives its name.
    pub fn say(
        &self,
        project: &Project,
        change: &Change,
        look: &Look,
        line: Option<(&str, &str)>,
        by: &str,
        text: &str,
    ) -> Found<String> {
        let line = line.map(|(file, number)| quote(project, look, file, number)).transpose()?;
        let mut random = [0; 4];
        File::open("/dev/urandom")?.read_exact(&mut random)?;
        let remark = Remark {
            id: format!("{:08x}", u32::from_be_bytes(random)),
            at: now(),
            by: by.into(),
            order: std::env::var(ORDER).ok().filter(|order| !order.is_empty()),
            commit: change.commit.clone(),
            saved: match &line {
                Some((file, ..)) => !look.unsaved.contains(&Name::new(file)?),
                None => !look.dirty,
            },
            line,
            text: text.into(),
        };
        self.add(&remark.written())?;
        Ok(remark.id)
    }

    /// Writes that a remark is solved. What an order starts does not say it of itself; it is no wall.
    pub fn solve(&self, id: &str, by: &str) -> Found<()> {
        if inside_order() {
            return wrong("this is inside an order, and only the person says that a remark is solved");
        }
        if !self.open.iter().any(|(remark, _)| remark.id == id) {
            return wrong(format!("there is no open remark {}", seen(id)));
        }
        let mut line = String::new();
        let mut said = Object::new(&mut line);
        said.put("id", &sha256(format!("{id} {by} {}", now()).as_bytes())[..8]).put("at", &now());
        said.put("kind", "solved").put("of", id).put("by", by);
        said.end();
        self.add(&line)
    }
}

fn unread(why: &Trouble) -> String {
    format!("NOT KNOWN: some remarks cannot be read: {}", seen(why.said()))
}

fn now() -> String {
    moment(SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs() as i64)
}

fn quote(project: &Project, look: &Look, file: &str, number: &str) -> Found<(String, u64, String)> {
    let (aside, name) = (&project.aside, Name::new(file)?);
    if tree::secret(&name) {
        return wrong(format!("{} has the name of a secret, and a remark is not one: say it of all of the change", seen(file)));
    }
    let Some(said) = tree::blob(aside, &tree::files(aside, &look.after)?, &name)? else {
        return wrong(format!("{} is no file of what is shown: say it of all of the change", seen(file)));
    };
    let mut lines = said.strip_suffix(b"\n").unwrap_or(&said).split(|&byte| byte == b'\n');
    let at = number.parse::<u64>().ok().filter(|at| *at > 0);
    match at.and_then(|at| Some((at, lines.nth(usize::try_from(at).ok()? - 1)?))) {
        Some((at, line)) => Ok((name.as_str().into(), at, cut(&decoded(line.strip_suffix(b"\r").unwrap_or(line)), QUOTE).into())),
        None => wrong(format!("{} has no line {}", seen(file), seen(number))),
    }
}

/// It is no wall.
pub fn inside_order() -> bool {
    std::env::var_os(ORDER).is_some_and(|order| !order.is_empty())
}

/// What comes in, in the process that can read from a terminal: a remark, or the message of a commit.
pub fn heard(what: &str) -> Found<Vec<u8>> {
    let mut said = Vec::new();
    stdin().lock().take(TEXT + 1).read_to_end(&mut said)?;
    if said.len() as u64 > TEXT {
        return wrong(format!("{what} has at most {TEXT} bytes"));
    }
    if std::str::from_utf8(&said).map_or(true, |said| strip(said).is_empty()) {
        return wrong(format!("{what} is a text, which is read from the standard input: … < text"));
    }
    Ok(said)
}

pub fn received(what: &str) -> Found<String> {
    Ok(strip(&from_system(&heard(what)?)).into())
}

/// Who says it, as they declare, or else the name that Git has for this user. What an order starts is not the person.
pub fn who(project: &Project, root: &Path, by: Option<String>) -> Found<String> {
    let by = match by {
        None if std::env::var_os(ORDER).is_some() => Some("the agent of an order".into()),
        None => {
            let said = project.aside.inside(root)?.ask(&["config", "--list", "--includes", "-z"])?;
            parts(&said).filter_map(|one| one.strip_prefix("user.name\n").map(String::from)).last()
        }
        by => by,
    };
    match by.map(|by| strip(&by).to_string()).filter(|by| !by.is_empty()) {
        Some(by) => Ok(cut(&by, 100).into()),
        None => wrong("nobody knows who says it: --by=<who>"),
    }
}

/// The changes whose folders can have remarks of one: that where they are written, and its own.
pub fn places<'a>(project: &'a Project, change: &'a Change, root: &'a Path) -> impl Iterator<Item = &'a Change> {
    let over = place(project, change, root);
    project.changes.iter().filter(move |one| one.folder.as_deref() == Some(over) || one.name == change.name)
}

fn joins(folder: &Path) -> Found<bool> {
    let rules = safe_fs::read(folder, &Name::new(&format!("{REMARKS}/.gitattributes"))?, Some(LARGEST))?.unwrap_or_default();
    let is_ours = |line: &str| line.split_whitespace().eq(JOIN.split_whitespace());
    Ok(from_system(&rules).lines().any(is_ours))
}

/// The open remarks of a change that is not here, as after its branch got another name.
pub fn lost(project: &Project, root: &Path) -> Option<String> {
    lost_in(project, root)
        .unwrap_or_else(|why| Some(format!("Nobody knows whose the remarks of {REMARKS} are: {}", seen(why.said()))))
}

fn lost_in(project: &Project, root: &Path) -> Found<Option<String>> {
    let folder = project.main.folder.as_deref().unwrap_or(root);
    let known: BTreeSet<String> = project.changes.iter().map(file).collect();
    let (mut names, mut many) = (Vec::new(), 0);
    for (name, _) in safe_fs::list(folder, &Name::new(REMARKS)?)? {
        let name = Name::new(&format!("{REMARKS}/{name}"))?;
        if !name.as_str().ends_with(".jsonl") || known.contains(name.as_str()) {
            continue;
        }
        let mut read = All::default();
        read.add(&safe_fs::read(folder, &name, Some(LARGEST))?.unwrap_or_default(), false);
        let open = read.remarks.iter().filter(|(remark, _)| read.is_open(remark)).count();
        if open > 0 {
            many += open;
            names.push(name);
        }
    }
    let names = show::named(&names, show::SOME);
    let said =
        format!("{} of no change that is here, as after its branch got another name: {names}", show::count(many, "open remark"));
    Ok((many > 0).then_some(said))
}

/// What the folders of these have in the place of the remarks and in no commit: it is not in what is shown, whatever it is.
pub fn unsaved<'a>(project: &Project, changes: impl Iterator<Item = &'a Change>) -> Vec<String> {
    let mut found = Vec::new();
    for change in changes {
        let Some(folder) = &change.folder else { continue };
        if let Err(why) = unsaved_in(project, folder, &change.commit, &mut found) {
            found.push(format!("Nobody knows what {REMARKS} of {} has: {}", named(folder), seen(why.said())));
        }
    }
    found
}

fn unsaved_in(project: &Project, folder: &Path, commit: &str, notes: &mut Vec<String>) -> Found<()> {
    let (aside, over) = (&project.aside, Name::new(REMARKS)?);
    if !safe_fs::exists(folder, &over)? {
        return Ok(());
    }
    let names = tree::read(aside, folder, commit, &[], &[over])?.others(aside, commit)?;
    if !names.is_empty() {
        let names = show::named(&names, show::SOME);
        let how = if project.main.folder.as_deref() == Some(folder) {
            ". To save it there, --diff of the main line says how"
        } else {
            ". Save it before the merge, with `git add progress/changes` and `git commit`"
        };
        notes.push(format!("Not saved in a commit, and not in what is shown: {names}, in {}{how}", named(folder)));
    }
    let ours = |name: &str| within(name, REMARKS) || within(REMARKS, name);
    let left = ignored(aside, &aside.inside(folder)?, folder)?.into_iter().map(|(name, _)| name);
    let left: Vec<Name> = left.filter(|name| ours(name.as_str())).collect();
    if !left.is_empty() {
        let names = show::named(&left, show::SOME);
        notes.push(format!(
            "Git ignores {names}, in {}: what is said there stays in this computer, and only `--ask` takes it to another",
            named(folder)
        ));
    }
    Ok(())
}
