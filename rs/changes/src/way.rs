//! What a folder would lose with a merge (R11), from the files that it would leave there, or if it went (R13).
use std::collections::BTreeSet;
use std::io::Write;
use std::path::Path;

use base::error::{Found, wrong};
use base::text::{from_system, path};
use kernel::safe_fs::Name;

use crate::git::{IGNORED, parts, seen};
use crate::inner::{above, git_folder, has};
use crate::list::{Change, Project, named, quoted};
use crate::look::{Look, Merged, Received};
use crate::next::{git, switch};
use crate::save::{about, half};
use crate::tree::{self, REMARKS, within};
use crate::{show, state};

/// Names what is in the way of a merge in a folder. Whether nothing is, and that is known.
pub fn clear(project: &Project, place: &Path, merged: &Merged, out: &mut dyn Write) -> Found<bool> {
    let found = match merged {
        Ok((tree, _)) => in_the_way(project, place, tree).map_err(|why| why.said().to_string()),
        Err(why) => Err(why.said().to_string()),
    };
    let place = named(place);
    match found {
        Ok(names) if names.is_empty() => return Ok(true),
        Ok(names) => {
            let names = show::named(&names, usize::MAX);
            writeln!(out, "\nIN THE WAY, not saved in {place} and also in the merge: {names}.")?;
            writeln!(out, "Save them there or take them away first, or the merge stops or loses them.")?;
        }
        Err(why) => writeln!(out, "\nNobody knows what a merge would lose in {place}: {}.", seen(&why))?,
    }
    Ok(false)
}

/// What a folder has in no commit, where the merge writes or deletes something. `integrate` finds it only after all the checks, and what
/// Git ignores there is written over without a word.
fn in_the_way(project: &Project, place: &Path, tree: &str) -> Found<BTreeSet<Name>> {
    let (aside, top) = (&project.aside, place.canonicalize()?);
    let is_there = |one: &&Change| one.folder.as_ref().is_some_and(|folder| folder.canonicalize().is_ok_and(|one| one == top));
    let Some(Change { commit: tip, .. }) = project.changes.iter().find(is_there) else {
        return wrong("nobody looked at that folder");
    };
    let files = aside.files(tip, tree)?;
    let first = |name: &Name| Name::new(name.as_str().split('/').next().unwrap_or_default());
    let tops: BTreeSet<Name> = files.iter().map(|file| first(&file.name)).collect::<Found<_>>()?;
    let mut found = tree::read(aside, place, tip, &[], &tops.into_iter().collect::<Vec<_>>())?.others(aside, tip)?;
    let touches = |one: &str, other: &str| within(one, other) || within(other, one);
    found.retain(|name| files.iter().any(|file| touches(name.as_str(), file.name.as_str())));
    // A file takes the place of a folder with all that is ignored in it.
    for name in parts(&aside.inside(place)?.ask(&IGNORED)?) {
        let name = name.trim_end_matches('/');
        if files.iter().any(|file| file.kind != 'D' && within(name, file.name.as_str())) {
            found.insert(Name::new(name)?);
        }
    }
    let was = tree::files(aside, tip)?;
    for file in &files {
        for one in above(file.name.as_str()).chain([file.name.as_str()]) {
            let name = Name::new(one)?;
            if !was.contains_key(&name) && has(place, one)? {
                found.insert(name);
            }
        }
    }
    Ok(found)
}

/// The main line that has a commit, and the first commit of that line that had it.
fn since(project: &Project, commit: &str) -> Found<Option<(String, String)>> {
    let aside = &project.aside;
    let has = |other: &str| -> Found<bool> { Ok(aside.shared(commit, other)?.as_deref() == Some(commit)) };
    for (name, tip) in project.main.names().into_iter().zip(project.main.tips()) {
        if !has(tip)? {
            continue;
        }
        let without = format!("^{commit}");
        let args = ["rev-list", "--first-parent", "--timestamp", "--reverse", "--stdin"];
        let said = from_system(&aside.tell(aside.git(), &args, [tip, &without], b'\n')?);
        let line: Vec<&str> = said.lines().filter_map(|line| Some(line.split_once(' ')?.1)).collect();
        let (mut low, mut high) = (0, line.len());
        while low < high {
            let middle = (low + high) / 2;
            if has(line[middle])? { high = middle } else { low = middle + 1 }
        }
        let first = match line.get(low) {
            // One that comes right after it in that line did not bring it.
            Some(first) if about(aside, first)?.1.first().is_none_or(|before| before != commit) => first,
            _ => commit,
        };
        return Ok(Some((name, first.into())));
    }
    Ok(None)
}

/// It is in the main line: where, and what can go.
pub fn after(project: &Project, change: &Change, look: &Look, out: &mut dyn Write) -> Found<()> {
    let since = since(project, &change.commit)?;
    match &since {
        Some((line, commit)) => writeln!(out, "\nIt is in {}, since the commit {}.", seen(line), &commit[..12])?,
        None if look.received == Received::Yes => {
            writeln!(out, "\nWhat it has is in {}, with other commits.", seen(&project.main.name))?;
        }
        None => (),
    }
    let Some(folder) = &change.folder else { return Ok(()) };
    if let Err(why) = half(&project.aside, folder) {
        return Ok(writeln!(out, "Its folder stays: {}.", seen(why.said()))?);
    }
    let (aside, common) = (&project.aside, project.aside.shared_folder());
    if git_folder(folder)?.map(|git| git.canonicalize()).transpose()?.as_deref() == Some(common) {
        if let (Some(here), None) = (&project.main.here, &project.main.folder)
            && clear(project, folder, &Ok((here.clone(), Vec::new())), out)?
        {
            writeln!(out, "To go on in the main line: {}", switch(project, &git(folder)))?;
        }
        return Ok(());
    }
    // An order that begins has written nothing yet.
    if let Some(order) = state::order(common, folder)? {
        return Ok(writeln!(out, "The order {} works in its folder: wait for it.", seen(&order))?);
    }
    if since.is_none() && change.branch.is_none() {
        return Ok(writeln!(
            out,
            "It has no branch, and its commits would be lost with its folder. To keep them: {} switch -c feat/<name>",
            git(folder)
        )?);
    }
    // They are not in what is shown, and `git status` can be told to hide them.
    let remarks = tree::read(aside, folder, &change.commit, &[], &[Name::new(REMARKS)?])?.others(aside, &change.commit)?;
    if !remarks.is_empty() {
        let names = show::named(&remarks, usize::MAX);
        return Ok(writeln!(
            out,
            "Its folder has remarks that nobody saved. Save them or take them away before it goes: {names}"
        )?);
    }
    let inside = aside.inside(folder)?;
    let said = from_system(&inside.ask(&["worktree", "list", "--porcelain", "-z"])?);
    let mut others = said.split('\0').filter_map(|line| line.strip_prefix("worktree ").map(path));
    let top = folder.canonicalize()?;
    if let Some(other) = others.find(|one| one.canonicalize().is_ok_and(|one| one != top && one.starts_with(&top))) {
        return Ok(writeln!(out, "Its folder cannot go: {}, another one of the project, is in it.", named(&other))?);
    }
    let left: Vec<String> = parts(&inside.ask(&IGNORED)?).map(|name| seen(&name)).collect();
    if !left.is_empty() {
        writeln!(out, "Git ignores these files of its folder, and they go with it: {}.", left.join(", "))?;
    }
    Ok(writeln!(
        out,
        "When nobody needs its folder: {} -c status.showUntrackedFiles=normal worktree remove {}",
        git(project.main.folder.as_deref().unwrap_or(common)),
        quoted(folder)
    )?)
}
