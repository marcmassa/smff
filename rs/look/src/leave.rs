//! A project leaves the list of the panel; nothing of it is deleted. One where an order runs stays, and with it all that were to leave.
use std::io::Write;
use std::sync::Arc;
use std::time::Instant;

use base::error::{Found, wrong};
use base::files::real;
use base::text::visible;

use crate::list::{add_all, change, kept, place};
use crate::patience::ask;
use crate::told::here;
use crate::values::which;
use crate::workers::Kind;

/// The name of an order that runs in a folder; an error when it is not known. `orders` knows it.
pub type Runs = Arc<dyn Fn(&str) -> Found<Option<String>> + Send + Sync>;

/// The entries that name one of the folders: by their words, by where they lead or by what they are.
fn named(folders: &[String], entries: &[(String, String)]) -> Found<Vec<(String, String)>> {
    let mut paths = folders.iter().map(|folder| here(folder)).collect::<Found<Vec<_>>>()?;
    paths.extend(entries.iter().map(|(_, folder)| folder.clone()));
    // Two entries can be of one folder: each path is all these names.
    let names = |one: String| vec![which(&one).map_or(one.clone(), |is| format!("{is:?}")), real(&one), one];
    let answers = ask(paths.clone(), names).answers();
    let are: Vec<Vec<String>> = paths.into_iter().zip(answers).map(|(words, said)| said.unwrap_or(vec![words])).collect();
    let (asked, there) = are.split_at(folders.len());
    let is = |one: &[String], other: &[String]| one.iter().any(|name| other.contains(name));
    if let Some((folder, _)) = folders.iter().zip(asked).find(|(_, one)| !there.iter().any(|other| is(one, other))) {
        return wrong(format!("{} is not in the list, which is as it was", visible(folder, false)));
    }
    let leaves = entries.iter().zip(there).filter(|(_, other)| asked.iter().any(|one| is(one, other)));
    Ok(leaves.map(|(entry, _)| entry.clone()).collect())
}

/// The folders whose orders are known, or why nothing can leave. `beyond` hears of those that are not known.
fn free(folders: Vec<String>, runs: &Runs, beyond: &mut dyn Write) -> Result<Vec<String>, String> {
    let runs = Arc::clone(runs);
    let mut asked = ask(folders.clone(), move |folder| runs(&folder));
    asked.until = Instant::now() + Kind::Folder.limit();
    let mut known = Vec::new();
    for (folder, said) in folders.into_iter().zip(asked.answers()) {
        let shown = visible(&folder, false);
        let why = match said {
            Some(Ok(None)) => {
                known.push(folder);
                continue;
            }
            Some(Ok(Some(order))) => {
                let order = visible(&order, false);
                return Err(format!("the order {order} runs in {shown}: wait for it or stop it. The list is as it was"));
            }
            Some(Err(error)) => error.why(),
            None => "it does not answer".into(),
        };
        // Without who hears it, the work goes on: a project can have to come back.
        let _ = writeln!(beyond, "panel: it is not known whether an order runs in {shown}: {why}");
    }
    Ok(known)
}

/// Every folder leaves the list, or none. Orders are looked for before, and again once they are out: if one began, all come back to
/// their places. It gives those that stay, or why.
pub fn remove(folders: &[String], runs: &Runs, beyond: &mut dyn Write) -> Found<Result<Vec<String>, String>> {
    let entries = kept()?;
    let (gone, places): (Vec<_>, Vec<_>) = named(folders, &entries)?.into_iter().unzip();
    let known = match free(places, runs, beyond) {
        Ok(known) => known,
        Err(why) => return Ok(Err(why)),
    };
    let all = change(|all| all.retain(|one| !gone.contains(one)))?;
    let Err(why) = free(known, runs, beyond) else { return Ok(Ok(all)) };
    let back = change(|all| {
        let before: Vec<_> = entries.iter().map(|(kept, _)| kept).collect();
        let old = before.iter().copied().filter(|kept| gone.contains(kept) || all.contains(kept));
        *all = old.chain(all.iter().filter(|one| !before.contains(one))).cloned().collect();
    });
    let Err(error) = back else { return Ok(Err(why)) };
    wrong(format!("{why}, but without {}, which could not come back: {error}", visible(&gone.join(", "), false)))
}

/// `--add` and `--remove`: the exit code, 3 when an order runs there, or an error to print. `started` is the project of the panel.
pub fn command(
    add: bool,
    folders: &[String],
    started: &str,
    runs: &Runs,
    out: &mut dyn Write,
    beyond: &mut dyn Write,
) -> Found<u8> {
    let done = if add { Ok(add_all(folders, Some(started))?) } else { remove(folders, runs, beyond)? };
    let Ok(all) = done.map_err(|why| writeln!(beyond, "[FAIL] panel: {why}")) else { return Ok(3) };
    writeln!(out, "{}: {} project{}", place()?.display(), all.len(), if all.len() == 1 { "" } else { "s" })?;
    for kept in all {
        writeln!(out, "  {}", visible(&kept, false))?;
    }
    Ok(0)
}
