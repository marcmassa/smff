//! What comes next (R10, R11, R13): the commands to save, to review, to let in and to end, each whole, with its folder and with the
//! commit that was shown. Nothing here runs one.
use std::io::Write;
use std::path::Path;

use base::error::Found;
use base::text::{path, shown};
use kernel::optional;
use kernel::safe_fs::Name;

use crate::aside::Changed;
use crate::git::{parts, seen};
use crate::inner::at;
use crate::list::{Change, HERE, Project, SERVER, quoted};
use crate::look::{Look, Received};
use crate::save::{RECORDS, half};
use crate::show;
use crate::state::{Feature, States, is_code, is_state};
use crate::tree::{Seen, within};
use crate::way::{after, clear};

const BOOT: &str = ".agents/bootstrap.sh";
/// Without this, what Git ignores is written over. A merge that is no fast-forward does so whatever it is told.
const SWITCH: &str = "switch --no-overwrite-ignore";
/// With something prepared Git refuses a merge, and first it puts back files that it was told not to look at.
const PREPARED: &str = "diff --cached --stat --exit-code";

fn strange(files: &[Changed]) -> Option<String> {
    let all: Vec<String> = files
        .iter()
        .filter(|file| file.lines.is_none())
        .map(|file| format!("{} ({} bytes)", seen(file.name.as_str()), file.size.unwrap_or(0)))
        .collect();
    (!all.is_empty()).then(|| all.join(", "))
}

/// Whether these files are part of what a commit runs.
fn runs(project: &Project, folder: &Path, files: &[Changed], out: &mut dyn Write) -> Found<()> {
    let said = project.aside.inside(folder)?.ask(&["config", "--list", "--includes", "-z"])?;
    let mut all: Vec<String> = parts(&said).filter_map(|one| one.strip_prefix("core.hookspath\n").map(String::from)).collect();
    all.pop(); // that of this program, which turns them off
    let hooks = all.pop().filter(|hooks| !hooks.is_empty());
    let of = hooks.as_ref().map(|hooks| format!(" of {}", seen(hooks))).unwrap_or_default();
    writeln!(out, "\nIt runs the hooks{of}, the signature and the filters that this project has now, as any commit.")?;
    let Some(hooks) = hooks else { return Ok(()) };
    let place = match hooks.strip_prefix("~/") {
        Some(rest) => std::env::home_dir().unwrap_or_default().join(path(rest)),
        None => folder.join(path(&hooks)),
    };
    let (place, top) = (place.canonicalize().unwrap_or(place), folder.canonicalize()?);
    // The disk says how a name is written, where capitals are no difference.
    let inside = |file: &Path| file.starts_with(&place) || file.canonicalize().is_ok_and(|file| file.starts_with(&place));
    let ours = files.iter().map(|file| &file.name).filter(|name| inside(&top.join(path(name.as_str()))));
    let ours: Vec<&Name> = ours.collect();
    if !ours.is_empty() {
        writeln!(out, "THIS CHANGE WRITES THOSE HOOKS, and to save it runs them: {}.", show::named(ours, usize::MAX))?;
    }
    Ok(())
}

/// A change, and where and how it was asked for.
pub struct Next<'a> {
    pub project: &'a Project,
    pub change: &'a Change,
    pub look: &'a Look,
    pub states: &'a States<'a>,
    pub root: &'a Path,
    /// What shows it as it was shown now, with the secrets that were asked for.
    pub command: String,
}

/// After the difference, how to save it, with the `records` of the main line; and then, or else, what comes when it is saved.
pub fn say(next: &Next, diff: bool, records: Option<&Seen>, out: &mut dyn Write) -> Found<()> {
    if closes(next, out)? {
        return Ok(());
    }
    if diff {
        how(next, records, out)?;
    }
    if diff && !next.look.unsaved.is_empty() { Ok(()) } else { steps(next, out) }
}

/// A team proves and reviews a commit in files that are not in it, and only that last commit can be done: a save comes later.
fn closes(next: &Next, out: &mut dyn Write) -> Found<bool> {
    let Ok(Some(feature)) = next.states.feature(next.change) else { return Ok(false) };
    let (Some(approved), Some(folder)) = (feature.proved, &feature.folder) else { return Ok(false) };
    if !next.look.unsaved.iter().all(is_state) {
        return Ok(false);
    }
    writeln!(out, "\nWhat proves it is of its last commit, and of no later one: it is saved once the feature is done.")?;
    if approved {
        let (boot, id) = (boot(next, folder), shown(&feature.id).unwrap_or_default());
        writeln!(out, "\nNEXT: it is approved. To say that it is done:")?;
        writeln!(out, "  {boot} workflow-transition --feature-id={id} --target=done")?;
    } else {
        review(next, &feature, out)?;
    }
    Ok(true)
}

/// How to save what was shown, and in the main line what to do with the rest.
fn how(next: &Next, records: Option<&Seen>, out: &mut dyn Write) -> Found<()> {
    let Next { project, change, look, .. } = next;
    let (Some(folder), Some(Ok(has))) = (&change.folder, &look.seen) else { return Ok(()) };
    let has = records.unwrap_or(has);
    let files = project.aside.files(&change.commit, &has.tree)?;
    let place = quoted(folder);
    if !files.is_empty() && change.branch.is_none() {
        writeln!(out, "\nIt has no branch. Before it can be saved: git -C {place} switch -c feat/<name>")?;
    } else if let (false, Err(why)) = (files.is_empty(), half(&project.aside, folder)) {
        writeln!(out, "\nBefore it can be saved: {}.", seen(why.said()))?;
    } else if !files.is_empty() {
        if let Some(strange) = strange(&files) {
            writeln!(out, "\nNOT TEXT, and saved with the others: {strange}.")?;
        }
        // Also what the change has in a commit of before.
        runs(project, folder, &project.aside.files(&look.before, &has.tree)?, out)?;
        writeln!(out, "\nTo save it as it was shown, {}:", show::count(files.len(), "file"))?;
        // Not from a file, which could be one more in the folder that is saved.
        writeln!(out, "  echo '<message>' | {} --save={}", next.command, has.tree)?;
    }
    if records.is_none() {
        return Ok(());
    }
    let is_record = |name: &Name| RECORDS.iter().any(|one| within(name.as_str(), one));
    let others = look.unsaved.iter().filter(|name| !is_record(name));
    let (lists, rest): (Vec<&Name>, Vec<&Name>) =
        others.partition(|name| name.as_str() == "feature_list.json" || within(name.as_str(), "specs"));
    // As a path it would take all that the folder has, with what was left out.
    let is_folder = |name: &&Name| at(folder, name.as_str()).is_ok_and(|said| said.is_some_and(|said| said.is_dir()));
    let (folders, lists): (Vec<&Name>, Vec<&Name>) = lists.into_iter().partition(is_folder);
    if !folders.is_empty() {
        writeln!(out, "\nA folder is in the place of {}: that is saved by hand.", show::named(folders, show::SOME))?;
    }
    if !lists.is_empty() {
        let words = |names: &[&Name]| names.iter().filter_map(|name| shown(name.as_str())).collect::<Vec<_>>().join(" ");
        // One that `git rm` took is no more for `git add`, and it is for the commit.
        let mut there = lists.clone();
        there.retain(|name| at(folder, name.as_str()).is_ok_and(|said| said.is_some()));
        let (git, names) = (format!("git --literal-pathspecs -C {place}"), words(&lists));
        let add = if there.is_empty() { String::new() } else { format!("{git} add -- {} && ", words(&there)) };
        writeln!(out, "\nThe list of features and the specs are saved in the main line by you:")?;
        writeln!(out, "  {add}{git} commit -m '<what>' -- {names}")?;
    }
    if !rest.is_empty() {
        let names = show::named(rest, show::SOME);
        writeln!(out, "\nThe rest goes in a branch, where it can be looked at and saved: {names}")?;
        writeln!(out, "  git -C {place} switch -c feat/<name>")?;
    }
    Ok(())
}

/// SMFF for a folder, with the code of the main line: that of the folder can be what an agent wrote.
fn boot(next: &Next, folder: &Path) -> String {
    let code = next.project.main.folder.as_deref().unwrap_or(next.root);
    let of = if code == folder { String::new() } else { format!("ROOT_DIR={} ", quoted(folder)) };
    of + &quoted(&code.join(BOOT))
}

/// What comes after a change was looked at: it is saved, reviewed and let in, and then its folder goes.
fn steps(next: &Next, out: &mut dyn Write) -> Found<()> {
    let Next { project, change, look, states, root, command } = next;
    let main = seen(&project.main.name);
    if project.is_main(change) {
        return Ok(());
    }
    let stays = if !look.unsaved.is_empty() {
        format!(", to save it: {command} --diff ends with the command. It is reviewed and let in once it is in a commit.")
    } else if look.received != Received::No {
        if !look.dirty {
            return after(project, change, look, out);
        }
        format!(": its last commit is in {main}, and only what was not looked at or is left out stays here.")
    } else if project.main.here.is_none() {
        format!(": no branch of here is {main}, and nothing can enter it. `changes` says how to bring it.")
    } else if project.replaced {
        ": `git replace` gives something here another content, which a review and a merge would take, and it is not what was \
         shown. No command is given until it is taken away: git replace -l"
            .into()
    } else {
        String::new()
    };
    if !stays.is_empty() {
        return Ok(writeln!(out, "\nNEXT{stays}")?);
    }
    let Some((_, merged)) = look.merges.iter().flatten().next() else { return Ok(()) };
    let holder = project.main.folder.as_deref();
    if let Ok((_, names)) = merged
        && !names.is_empty()
    {
        writeln!(out, "\nNEXT: it cannot enter {main} with its conflict in {}.", show::named(names, usize::MAX))?;
        let place = change.folder.as_deref().or(holder).unwrap_or(root);
        if !clear(project, place, merged, out)? {
            return Ok(());
        }
        writeln!(out, "Bring that line into it, correct them, make the commit and look at it again:")?;
        let git = git(place);
        let branch = change.branch.as_deref().filter(|_| change.folder.is_none()).unwrap_or_default();
        let switch = if let Some(name) = branch.strip_prefix(HERE).and_then(shown) {
            format!("{git} {SWITCH} -- {name} && ")
        } else if let Some(name) = branch.strip_prefix(SERVER).and_then(shown) {
            // Git would look for a branch of here with its name, or for the one of another server.
            let name = if change.twin.is_some() { "feat/<name>".into() } else { name };
            format!("{git} {SWITCH} -c {name} {} && ", change.commit)
        } else {
            String::new()
        };
        let line = shown(&format!("{HERE}{}", project.main.name)).unwrap_or_default();
        return Ok(writeln!(out, "  {switch}{git} {PREPARED} && {git} merge {line}")?);
    }
    match states.feature(change) {
        Ok(Some(feature)) => review(next, &feature, out)?,
        Ok(None) => writeln!(out, "\nNEXT: no feature has the name of its branch, so nothing keeps a review of it.")?,
        Err(why) => writeln!(out, "\nNEXT: nobody knows whether it was reviewed: {}.", seen(why.said()))?,
    }
    let place = holder.unwrap_or(root);
    let factory = optional::installed(place, "factory").unwrap_or(false);
    // Without a folder, `integrate` writes no file.
    let clear = factory && holder.is_none() || clear(project, place, merged, out)?;
    // It can bring more than what was shown: what the main line of the server has and that of here lacks.
    let brought = merged.as_ref().ok().map(|(tree, _)| project.aside.files(project.main.tips()[0], tree)).transpose()?;
    if let Some(strange) = strange(brought.as_ref().unwrap_or(&look.files)) {
        writeln!(out, "\nNOT TEXT, and it enters with the others: {strange}.")?;
    }
    let what = change.branch.as_ref().map_or(format!("commit {}", &change.commit[..12]), |_| format!("branch {}", change.name));
    let message = shown(&format!("Merge {what}")).unwrap_or_default();
    let commit = &change.commit;
    if factory {
        writeln!(out, "\nTo let in the commit that was shown, once all the checks pass on the merge:")?;
        writeln!(
            out,
            "  {} integrate {commit} --into={} --message={message}",
            boot(next, place),
            shown(&project.main.written).unwrap_or_default()
        )?;
    } else if clear {
        writeln!(out, "\nTo let in the commit that was shown. Without the module `factory` nothing checks the merge:")?;
        let git = git(place);
        let switch = if holder.is_some() { String::new() } else { switch(project, &git) + " && " };
        writeln!(out, "  {switch}{git} {PREPARED} && {git} merge --no-ff -m {message} {commit}")?;
    } else {
        return Ok(writeln!(
            out,
            "\nThe command of its merge is given once nothing is in the way: Git would not say what it loses."
        )?);
    }
    Ok(writeln!(out, "Afterwards, what is left to do: {command}")?)
}

/// How to record the review of the commit that was shown.
fn review(next: &Next, feature: &Feature, out: &mut dyn Write) -> Found<()> {
    let Next { change, look, .. } = next;
    let id = seen(&feature.id);
    if feature.reviewed {
        return Ok(writeln!(out, "\nNEXT: the review of the feature {id} lets this version in.")?);
    }
    writeln!(out, "\nNEXT: nobody has approved this version of the feature {id}. It can enter all the same.")?;
    let Some(folder) = &feature.folder else {
        let works = feature.status == "in_progress";
        let why = if works { "no folder has its branch".into() } else { format!("it is {}", seen(&feature.status)) };
        return Ok(writeln!(out, "Its review cannot be recorded now: {why}.")?);
    };
    if look.dirty {
        writeln!(out, "What was left out has to be saved, or ignored by Git, before its review is recorded.")?;
    }
    let (boot, of) = (boot(next, folder), shown(&feature.id).unwrap_or_default());
    if feature.team.is_none() && !feature.noted {
        writeln!(
            out,
            "Its start is not noted, and without that nothing keeps a review of it. To note it, and then look here again:"
        )?;
        return Ok(writeln!(out, "  {boot} workflow-transition --feature-id={of} --target=in_progress")?);
    }
    let start = format!("{boot} workflow-review --feature-id={of} --reviewer='<who>' --evidence-ref='<where they said it>'");
    if let Some((roles, light)) = &feature.team {
        let role = if let [one] = &roles[..] { shown(one).unwrap_or_default() } else { "'<role>'".into() };
        let more = if *light { " --acceptance-evidence='<what was seen>'" } else { "" };
        let roles: Vec<String> = roles.iter().map(|role| seen(role)).collect();
        writeln!(out, "By the policy of the team, who reviews it is one of: {}. When they approve it:", roles.join(", "))?;
        // This review is of the commit that the folder has when it is recorded.
        let same = format!("test \"$({} rev-parse HEAD)\" = {}", git(folder), change.commit);
        writeln!(out, "  {same} && {start} --decision=approved --role={role}{more}")?;
        return Ok(writeln!(out, "There the feature is done before it enters: docs/workflow-contract.md says how.")?);
    }
    let records = if look.files.iter().any(|file| is_code(file.name.as_str())) { "" } else { " --only-records" };
    // A branch can have the name of a commit, and goes before it.
    let start = format!("  {start} --revision='{}^0'{records}", change.commit);
    writeln!(out, "When somebody who did not make it approves it:\n{start} --decision=approved")?;
    Ok(writeln!(out, "Only the owner can do without a review:\n{start} --decision=waived --reason='<why>'")?)
}

pub fn git(place: &Path) -> String {
    format!("git -C {}", quoted(place))
}

pub fn switch(project: &Project, git: &str) -> String {
    format!("{git} {SWITCH} {}", shown(&project.main.name).unwrap_or_default())
}
